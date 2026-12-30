"""Serve the offline dashboard, saved forecasts, and new count predictions."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Annotated
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictInt
from inference import predict
from live import router
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi import Request
from fastapi.responses import JSONResponse

DIST = Path(os.getenv("SECONDJAM_DIST", Path(__file__).resolve().parent / "dist"))
results = json.loads((DIST / "results.json").read_text(encoding="utf-8"))
model = json.loads((DIST / "model.json").read_text(encoding="utf-8"))
app = FastAPI(title="SecondJam AI", version="2.0")
app.include_router(router)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
UI = Path(__file__).resolve().parent / "monitor"
app.mount("/monitor", StaticFiles(directory=UI), name="monitor")


@app.middleware("http")
async def same_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method not in {"GET", "HEAD"}
        and origin
        and origin != str(request.base_url).rstrip("/")
    ):
        return JSONResponse({"detail": "Use the local dashboard to upload."}, 403)
    res = await call_next(request)
    res.headers["X-Frame-Options"] = "DENY"
    res.headers["Cache-Control"] = "no-store"
    return res


@app.get("/")
def dashboard():
    return FileResponse(UI / "index.html", media_type="text/html")


@app.get("/lab")
def lab():
    return FileResponse(DIST / "index.html", media_type="text/html")


@app.get("/api/health")
def health():
    return {"status": "ok", "source": results["source"], "latest": results["end"]}


@app.get("/api/metrics")
def metrics():
    return results["metrics"]


@app.get("/api/origins")
def origins():
    return [r["time"] for r in results["replays"]]


@app.get("/api/forecast")
def forecast(issued_at: str | None = None):
    if issued_at is None:
        return results["replays"][-1]
    for record in results["replays"]:
        if record["time"] == issued_at:
            return record
    raise HTTPException(404, "Unknown timestamp. See /api/origins.")


Count = Annotated[StrictInt, Field(ge=0, le=10000000)]


class History(BaseModel):
    issued_at: str = Field(
        description="End of last interval in local YYYY-MM-DD HH:MM format",
        max_length=16,
    )
    counts: list[Count | None] = Field(
        min_length=4032,
        max_length=4032,
        description="14 days in ascending 5-minute intervals. Use null for a missing reading.",
    )
    steps: StrictInt = Field(default=288, ge=1, le=288)


@app.post("/api/predict")
def new_forecast(request: History):
    try:
        stamp = datetime.strptime(request.issued_at, "%Y-%m-%d %H:%M")
        if stamp.year > 9998:
            raise ValueError("Date outside supported range.")
        if request.counts.count(None) > 806:
            raise ValueError("Need at least 80% coverage in the input history.")
        values = predict(model, stamp, request.counts, request.steps)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"issued_at": request.issued_at, "interval_minutes": 5, "prediction": values}
