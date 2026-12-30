"""Test the local inference service using the final two weeks of UCI history."""

import csv
import json
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen


def sample():
    with (Path(__file__).parent / "data/Dodgers.data").open() as handle:
        rows = list(csv.reader(handle))
    while int(rows[-1][1]) < 0:
        rows.pop()
    counts = [int(v) if int(v) >= 0 else None for _, v in rows[-4032:]]
    issued = datetime.strptime(rows[-1][0], "%m/%d/%Y %H:%M")
    return dict(issued_at=issued.strftime("%Y-%m-%d %H:%M"), counts=counts, steps=288)


if __name__ == "__main__":
    req = Request(
        "http://127.0.0.1:8000/api/predict",
        data=json.dumps(sample()).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=15) as r:
        result = json.load(r)
    for minutes in [15, 30, 60, 1440]:
        print(
            f"+{minutes} min: {result['prediction'][minutes//5-1]} vehicles in 5 minutes"
        )
