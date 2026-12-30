"""Train on the readings for a single road already stored locally."""

import argparse
import csv
import json
import tempfile
from pathlib import Path
from live import HOME, connect
from train import build, save


def main(road):
    with connect() as db:
        rows = db.execute(
            "SELECT ts,n FROM readings WHERE road=? ORDER BY ts", (road,)
        ).fetchall()
    if not rows:
        raise SystemExit("No readings. Use the exact road name from the monitor.")
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "counts.csv"
        with path.open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(["timestamp", "count"])
            w.writerows(rows)
        try:
            model, payload = build(path)
        except ValueError as ex:
            raise SystemExit(str(ex)) from ex
    save(payload, HOME / "report")
    tmp = HOME / "trained.tmp"
    tmp.write_text(
        json.dumps(dict(model=model, road=road, end=payload["end"])), encoding="utf8"
    )
    tmp.replace(HOME / "trained.json")
    print("Active model:", road, "through", payload["end"])
    print("Evaluation:", HOME / "report/index.html")
    print("The monitor uses it when at least 80% of the latest 14 days are available.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("road")
    main(parser.parse_args().road)
