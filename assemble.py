"""Refresh the offline page after editing front-end code, without retraining."""

import json
from train import ROOT, save

if __name__ == "__main__":
    out = ROOT / "dist"
    save(json.loads((out / "results.json").read_text(encoding="utf-8")), out)
