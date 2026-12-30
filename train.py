"""Fit a traffic count forecaster, backtest, and build offline dashboard assets."""

import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
from inference import export_trees, predict
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent
DAY = 288
WEEK = DAY * 7
STEPS = [3, 6, 12, 288]


def load_counts(path=None):
    if path:
        data = pd.read_csv(path, usecols=["timestamp", "count"])
        stamp = pd.to_datetime(data.timestamp, format="%Y-%m-%d %H:%M")
    else:
        data = pd.read_csv(ROOT / "data/Dodgers.data", names=["timestamp", "count"])
        stamp = pd.to_datetime(data.timestamp, format="%m/%d/%Y %H:%M")
    if stamp.isna().any() or stamp.duplicated().any() or (stamp.dt.minute % 5).any():
        raise ValueError("Each five-minute time boundary must occur at most once.")
    v = pd.to_numeric(data["count"], errors="raise").replace(-1, np.nan)
    if ((v < 0) | (v % 1 != 0) & v.notna()).any():
        raise ValueError(
            "Use nonnegative integer counts. Use -1 or blanks for missing readings."
        )
    if stamp.max() - stamp.min() > pd.Timedelta(days=366 * 3):
        raise ValueError("Provide at most three years at a time.")
    s = pd.Series(v.to_numpy(float), index=stamp).sort_index().asfreq("5min")
    s = (
        s.loc[s.first_valid_index() : s.last_valid_index()]
        if s.notna().any()
        else s.iloc[:0]
    )
    if len(s) < 42 * DAY or s.isna().mean() > 0.20:
        raise ValueError(
            "Need at least 42 days from first to last valid reading with >=80% coverage."
        )
    return s


def features(s):
    y = s.to_numpy()
    # Causal histories only. Rolling averages skip missing observations.
    recent = [s.rolling(n, min_periods=1).mean().to_numpy() for n in (3, 12)]

    def make(origin, horizon):
        target = origin + horizon
        clock = s.index[0].hour * 12 + s.index[0].minute // 5 + target
        dow = (s.index[0].dayofweek + clock // DAY) % 7
        slot = clock % DAY
        angle = 2 * np.pi * slot / DAY
        # For a 24h forecast, even the most recent daily lag is known at issue.
        return np.column_stack(
            [
                slot,
                np.sin(angle),
                np.cos(angle),
                dow,
                dow >= 5,
                horizon,
                y[origin],
                recent[0][origin],
                recent[1][origin],
                y[target - DAY],
                y[target - WEEK],
                y[target - 2 * WEEK],
                recent[1][target - WEEK],
            ]
        )

    return make


def score(y, p):
    err = p - y
    return dict(
        mae=round(float(abs(err).mean()), 3),
        rmse=round(float(np.sqrt((err**2).mean())), 3),
        n=len(y),
    )


def counts(x):
    return [round(float(v), 2) if np.isfinite(v) else None for v in x]


@threadpool_limits.wrap(limits=2)
def build(path=None):
    s = load_counts(path)
    y = s.to_numpy()
    make = features(s)
    valid_from, test_from = int(len(s) * 0.70), int(len(s) * 0.85)
    rng = np.random.default_rng(42)
    # Sample training pairs rather than expanding every possible horizon.
    n = min(320000, 10 * valid_from)
    origin = rng.integers(2 * WEEK, valid_from - 1, size=n)
    horizon = rng.integers(1, DAY + 1, size=n)
    horizon[::2] = rng.integers(1, 13, size=len(horizon[::2]))
    target = origin + horizon
    keep = (target < valid_from) & np.isfinite(y[origin]) & np.isfinite(y[target])
    # Repeated draws of an identical origin/horizon should carry no extra weight.
    o, h = np.unique(np.stack([origin[keep], horizon[keep]]), axis=1)
    X, z = make(o, h), y[o + h]
    if len(z) < 1000:
        raise ValueError("Too few training pairs.")
    md = float(np.median(y[:valid_from][np.isfinite(y[:valid_from])]))

    def fill(a):
        return np.nan_to_num(a, nan=md)

    linear = make_pipeline(StandardScaler(), Ridge(alpha=10)).fit(fill(X), z)
    model = HistGradientBoostingRegressor(
        max_iter=110,
        max_leaf_nodes=23,
        learning_rate=0.085,
        l2_regularization=2.0,
        early_stopping=False,
        random_state=42,
    ).fit(X, z)

    def predictions(o, h):
        x = make(o, h)
        return {
            "Boosted trees": model.predict(x).clip(0),
            "Ridge": linear.predict(fill(x)).clip(0),
            "Last week": np.where(np.isfinite(y[o + h - WEEK]), y[o + h - WEEK], md),
            "Last reading": y[o],
        }

    metrics = {}
    for name, lo, hi in [
        ("validation", valid_from, test_from),
        ("test", test_from, len(s)),
    ]:
        metrics[name] = {}
        for step in STEPS:
            starts = np.arange(lo, hi - step)
            good = np.isfinite(y[starts]) & np.isfinite(y[starts + step])
            starts = starts[good]
            if len(starts) < 25:
                raise ValueError(
                    f"Insufficient pairs in {name} for horizon {step*5} min."
                )
            pred = predictions(starts, np.full_like(starts, step))
            metrics[name][str(step * 5)] = {
                k: score(y[starts + step], v) for k, v in pred.items()
            }
    # Generate replay data in a batch. Only targets after issue are displayed as actuals.
    starts = np.arange(test_from, len(s) - DAY)
    starts = starts[np.isfinite(y[starts]) & (s.index[starts].minute == 0)]
    if len(starts) > 720:
        starts = starts[-720:]
    starts = np.append(starts, len(s) - 1)
    grid = np.tile(np.arange(1, DAY + 1), len(starts))
    forecast = (
        model.predict(make(np.repeat(starts, DAY), grid)).clip(0).reshape(-1, DAY)
    )
    replays = []
    fmt = "%Y-%m-%d %H:%M"
    for i, f in zip(starts, forecast):
        replays.append(
            dict(
                time=s.index[i].strftime(fmt),
                current=int(y[i]),
                prediction=counts(f),
                actual=counts(y[i + 1 : i + DAY + 1]),
            )
        )
    cap = max(2, round(float(np.nanpercentile(y[:valid_from], 85))))
    export = export_trees(model)
    recent = [int(v) if np.isfinite(v) else None for v in y[-2 * WEEK :]]
    check = predict(export, s.index[-1].to_pydatetime(), recent)
    np.testing.assert_allclose(check, forecast[-1], atol=0.00501)
    return export, dict(
        source="Custom CSV" if path else "UCI · Glendale on-ramp, Los Angeles",
        custom=bool(path),
        rows=len(s),
        missing=int(s.isna().sum()),
        pairs=len(z),
        start=s.index[0].strftime(fmt),
        validation=s.index[valid_from].strftime(fmt),
        test=s.index[test_from].strftime(fmt),
        end=s.index[-1].strftime(fmt),
        metrics=metrics,
        capacity=cap,
        replays=replays,
    )


def save(payload, folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    raw = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    template = (ROOT / "static/index.html").read_text(encoding="utf-8")
    html = template.replace(
        "/*STYLE*/", (ROOT / "static/style.css").read_text(encoding="utf-8")
    )
    html = html.replace("/*DATA*/", raw).replace(
        "/*APP*/", (ROOT / "static/app.js").read_text(encoding="utf-8")
    )
    (folder / "index.html").write_text(html, encoding="utf-8")
    (folder / "results.json").write_text(raw, encoding="utf-8")
    (folder / "metrics.json").write_text(
        json.dumps(payload["metrics"], indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, help="Local CSV with timestamp,count columns")
    p.add_argument("--out", type=Path, default=ROOT / "dist")
    args = p.parse_args()
    export, result = build(args.csv)
    save(result, args.out)
    (args.out / "model.json").write_text(
        json.dumps(export, separators=(",", ":")), encoding="utf-8"
    )
    print(json.dumps(result["metrics"]["test"], indent=2))
    print("Open", args.out / "index.html")
