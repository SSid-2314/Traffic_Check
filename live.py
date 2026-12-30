"""Append five-minute sensor observations to a local SQLite database."""

import csv
import io
import json
import math
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StrictInt, ValidationError
from inference import predict

ROOT = Path(__file__).resolve().parent
HOME = Path(os.getenv("SECONDJAM_HOME", ROOT / "local"))
IST = timezone(timedelta(hours=5, minutes=30))
FMT = "%Y-%m-%d %H:%M"
STEP = timedelta(minutes=5)
MAX_BYTES = 10 * 1024 * 1024
router = APIRouter(prefix="/api/live")


def now():
    return datetime.now(IST).replace(tzinfo=None)


def error(msg):
    raise HTTPException(422, msg)


def road_name(name):
    name = name.strip()
    if not 1 <= len(name) <= 70 or not name.isprintable() or name[0] in "=+-@":
        error(
            "Enter a road or sensor name of 1 to 70 characters, starting with a letter or number."
        )
    return name


class Reading(BaseModel):
    timestamp: str
    count: Annotated[StrictInt, Field(ge=0, le=10_000_000)]
    speed_kmh: float | None = Field(default=None, ge=0, le=300, allow_inf_nan=False)
    model_config = {"extra": "forbid"}


class Submission(Reading):
    road: str
    free_flow_kmh: float | None = Field(default=None, gt=0, le=300, allow_inf_nan=False)
    capacity: int | None = Field(default=None, gt=0, le=10_000_000)


@contextmanager
def connect():
    HOME.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(HOME / "traffic.sqlite3", timeout=15)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS roads(name TEXT PRIMARY KEY, free REAL, capacity INTEGER)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS readings(road TEXT, ts TEXT, n INTEGER, speed REAL, PRIMARY KEY(road,ts))"
            )
            yield db
    finally:
        db.close()


def normalize(stamp, instant):
    try:
        dt = datetime.fromisoformat(stamp.strip())
    except (ValueError, AttributeError):
        error("Expected timestamp YYYY-MM-DD HH:MM in IST.")
    if not re.match(r"^\d{4}-\d\d-\d\d[ T]\d\d:\d\d", stamp.strip()) or dt.year < 1970:
        error(
            "Use a full date and time from 1970 onwards, for example 2026-12-30 09:00."
        )
    if dt.tzinfo:
        dt = dt.astimezone(IST).replace(tzinfo=None)
    if dt.minute % 5 or dt.second or dt.microsecond:
        error("Use a completed five-minute boundary, such as 09:00, 09:05 or 09:10.")
    if dt > instant:
        error("The timestamp is in the future. Use the last completed interval in IST.")
    return dt.strftime(FMT)


def parse_csv(raw):
    try:
        stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
        reader = csv.DictReader(stream, strict=True)
        cols = [c.strip().lower() for c in reader.fieldnames or []]
        if len(set(cols)) != len(cols) or set(cols) not in (
            {"timestamp", "count"},
            {"timestamp", "count", "speed_kmh"},
        ):
            error(
                "CSV headers must be timestamp,count or timestamp,count,speed_kmh. Upload one road per file."
            )
        reader.fieldnames = cols
        rows = []
        for row in reader:
            if (
                None in row
                or not row.get("timestamp")
                or not re.fullmatch(r"[0-9]{1,8}", (row.get("count") or "").strip())
            ):
                error(
                    f"Line {reader.line_num}: enter a timestamp and a nonnegative integer count."
                )
            speed = (row.get("speed_kmh") or "").strip()
            try:
                rows.append(
                    Reading(
                        timestamp=row["timestamp"],
                        count=int(row["count"]),
                        speed_kmh=speed or None,
                    )
                )
            except ValidationError:
                error(
                    f"Line {reader.line_num}: check count and speed. Use 0–300 km/h or a blank speed."
                )
            if len(rows) > 320000:
                error("Split the file into batches of at most 320,000 rows.")
        if not rows:
            error("The file has no readings.")
        return rows
    except (UnicodeError, csv.Error):
        error("Save the file as a UTF-8 comma-separated CSV.")


def store(road, rows, free=None, capacity=None):
    road = road_name(road)
    if free is not None and (not math.isfinite(free) or not 0 < free <= 300):
        error("Free-flow speed must be above 0 and at most 300 km/h.")
    if capacity is not None and not 1 <= capacity <= 10_000_000:
        error("Capacity must be a positive vehicle count per five minutes.")
    instant = now()
    pending = {}
    for i, r in enumerate(rows, 1):
        try:
            ts = normalize(r.timestamp, instant)
        except HTTPException as ex:
            error(f"Reading {i}: {ex.detail}")
        if ts in pending:
            error(
                f"Duplicate timestamp {ts} inside the batch. Keep only one row per interval."
            )
        pending[ts] = (road, ts, r.count, r.speed_kmh)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """INSERT INTO roads VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET
                    free=coalesce(excluded.free,roads.free),capacity=coalesce(excluded.capacity,roads.capacity)""",
            (road, free, capacity),
        )
        before = db.execute(
            "SELECT count(*) FROM readings WHERE road=?", (road,)
        ).fetchone()[0]
        db.executemany(
            """INSERT INTO readings VALUES (?,?,?,?) ON CONFLICT(road,ts)
          DO UPDATE SET n=excluded.n,speed=excluded.speed""",
            pending.values(),
        )
        total = db.execute(
            "SELECT count(*) FROM readings WHERE road=?", (road,)
        ).fetchone()[0]
    return dict(
        road=road,
        inserted=total - before,
        replaced=len(rows) - (total - before),
        total=total,
    )


@router.post("/upload")
async def upload(
    request: Request,
    road: str,
    free_flow_kmh: float | None = None,
    capacity: int | None = None,
):
    if request.headers.get("content-type", "").split(";")[0] not in (
        "text/csv",
        "application/octet-stream",
    ):
        raise HTTPException(415, "Send raw CSV bytes with Content-Type text/csv.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Maximum CSV size is 10 MiB.")
        raw.extend(chunk)

    def process():
        return store(road, parse_csv(raw), free_flow_kmh, capacity)

    return await run_in_threadpool(process)


@router.post("/reading")
def submit(item: Submission):
    return store(item.road, [item], item.free_flow_kmh, item.capacity)


@router.get("/roads")
def roads():
    with connect() as db:
        return [
            dict(r)
            for r in db.execute("SELECT name, free, capacity FROM roads ORDER BY name")
        ]


def assessment(count, speed, free, capacity):
    if speed is not None and free:
        ratio = speed / free
        return (
            (
                "Congested"
                if ratio < 0.5
                else "Slowing" if ratio < 0.8 else "Free flowing"
            ),
            "speed",
            round(100 * ratio, 1),
        )
    if capacity:
        ratio = count / capacity
        return (
            (
                "At capacity"
                if ratio >= 1
                else "High volume" if ratio >= 0.80 else "Below 80% capacity"
            ),
            "volume",
            round(100 * ratio, 1),
        )
    return ("Count only", "count", None)


def forecast(db, road, end, recent):
    # Only use a locally trained model for its registered road and later timestamps.
    path = HOME / "trained.json"
    if path.is_file():
        trained = json.loads(path.read_text(encoding="utf8"))
        if trained["road"] == road and trained["end"] <= end.strftime(FMT):
            start = end - 4031 * STEP
            history = dict(
                db.execute(
                    "SELECT ts,n FROM readings WHERE road=? AND ts>=? ORDER BY ts",
                    (road, start.strftime(FMT)),
                )
            )
            values = [
                history.get((start + i * STEP).strftime(FMT)) for i in range(4032)
            ]
            if values.count(None) <= 806:
                return "Local boosted trees", predict(trained["model"], end, values, 12)
    # Transparent fallback for new sensors. Never silently apply the US ramp model.
    tail = [r["count"] for r in recent if r["count"] is not None][-3:]
    return (
        f"Mean of {len(tail)} recent reading(s)",
        [round(sum(tail) / len(tail), 1)] * 12,
    )


@router.get("/status")
def status(road: str):
    road = road_name(road)
    with connect() as db:
        db.execute("BEGIN")
        ref = db.execute(
            "SELECT free,capacity FROM roads WHERE name=?", (road,)
        ).fetchone()
        if ref is None:
            raise HTTPException(404, "Upload a reading for this road first.")
        latest = db.execute(
            "SELECT * FROM readings WHERE road=? ORDER BY ts DESC LIMIT 1", (road,)
        ).fetchone()
        end = datetime.strptime(latest["ts"], FMT)
        rows = {
            r["ts"]: r
            for r in db.execute(
                "SELECT * FROM readings WHERE road=? AND ts>=?",
                (road, (end - 11 * STEP).strftime(FMT)),
            )
        }
        recent = []
        for i in range(11, -1, -1):
            ts = (end - i * STEP).strftime(FMT)
            entry = rows.get(ts)
            recent.append(
                dict(
                    timestamp=ts,
                    count=entry["n"] if entry else None,
                    speed_kmh=entry["speed"] if entry else None,
                )
            )
        method, pred = forecast(db, road, end, recent)
    seconds = (now() - end).total_seconds()
    age = int(seconds // 60)
    label, basis, ratio = assessment(
        latest["n"], latest["speed"], ref["free"], ref["capacity"]
    )
    return dict(
        road=road,
        latest=recent[-1],
        recent=recent,
        observed=len(rows),
        age_minutes=age,
        fresh=0 <= seconds <= 600,
        condition=label,
        basis=basis,
        percent=ratio,
        free_flow_kmh=ref["free"],
        capacity=ref["capacity"],
        method=method,
        forecast=pred,
    )


@router.get("/export")
def export(road: str):
    with connect() as db:
        rows = db.execute(
            "SELECT ts,n,speed FROM readings WHERE road=? ORDER BY ts",
            (road_name(road),),
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["timestamp", "count", "speed_kmh"])
        writer.writerows(rows)
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=readings.csv"},
    )
