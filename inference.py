"""Apply exported gradient boosted trees without deserializing Python objects."""

from datetime import datetime, timedelta
from math import sin, cos, pi


def export_trees(model):
    """Convert sklearn 1.8 numeric trees to portable JSON for this model."""
    trees = []
    for (predictor,) in model._predictors:
        tree = []
        for node in predictor.nodes:
            if node["is_leaf"]:
                tree.append([float(node["value"])])
            else:
                assert not node["is_categorical"]
                tree.append(
                    [
                        int(node["feature_idx"]),
                        float(node["num_threshold"]),
                        int(node["left"]),
                        int(node["right"]),
                        bool(node["missing_go_to_left"]),
                    ]
                )
        trees.append(tree)
    return dict(base=float(model._baseline_prediction.item()), trees=trees, version=1)


def predict_one(export, features):
    total = export["base"]
    for tree in export["trees"]:
        node = tree[0]
        while len(node) > 1:
            column, threshold, left, right, missing_left = node
            value = features[column]
            take_left = missing_left if value is None else value <= threshold
            node = tree[left if take_left else right]
        total += node[0]
    return max(0.0, total)


def predict(export, issued: datetime, values, steps=288):
    """values[-1] is the count for the five minutes ending at issued."""
    if (
        issued.minute % 5
        or issued.second
        or issued.microsecond
        or issued.tzinfo is not None
    ):
        raise ValueError("Use local time aligned to five minutes, without a time zone.")
    if len(values) < 4032 or values[-1] is None or not 1 <= steps <= 288:
        raise ValueError(
            "Need 4032 five-minute counts ending in a valid reading and 1–288 steps."
        )

    def avg(i, n):
        valid = [v for v in values[i - n + 1 : i + 1] if v is not None]
        return sum(valid) / len(valid) if valid else None

    last = len(values) - 1
    output = []
    for h in range(1, steps + 1):
        dt = issued + timedelta(minutes=5 * h)
        slot = dt.hour * 12 + dt.minute // 5
        angle = 2 * pi * slot / 288
        j = last + h
        row = [
            slot,
            sin(angle),
            cos(angle),
            dt.weekday(),
            dt.weekday() >= 5,
            h,
            values[last],
            avg(last, 3),
            avg(last, 12),
            values[j - 288],
            values[j - 2016],
            values[j - 4032],
            avg(j - 2016, 12),
        ]
        output.append(round(predict_one(export, row), 2))
    return output
