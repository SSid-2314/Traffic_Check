import unittest
import numpy as np
from fastapi.testclient import TestClient
from api import app, results
from example_client import sample
from train import features, load_counts, DAY, WEEK


class TestDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_page(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("SecondJam", res.text)
        self.assertEqual(self.client.get("/api/health").json()["status"], "ok")

    def test_saved_forecast(self):
        times = self.client.get("/api/origins").json()
        for ts in (times[0], times[-1]):
            res = self.client.get("/api/forecast", params={"issued_at": ts}).json()
            self.assertEqual(len(res["prediction"]), 288)
        self.assertEqual(
            self.client.get("/api/forecast?issued_at=invalid").status_code, 404
        )

    def test_model_export(self):
        if results["custom"]:
            self.skipTest("Reference comparison requires bundled UCI data")
        response = self.client.post("/api/predict", json=sample())
        self.assertEqual(response.status_code, 200)
        np.testing.assert_allclose(
            response.json()["prediction"],
            self.client.get("/api/forecast").json()["prediction"],
            atol=0.01,
        )

    def test_reject_bad_history(self):
        history = sample()
        history["counts"][-1] = None
        self.assertEqual(
            self.client.post("/api/predict", json=history).status_code, 422
        )
        history["counts"] = [-1]
        self.assertEqual(
            self.client.post("/api/predict", json=history).status_code, 422
        )

    def test_future_does_not_change_features(self):
        s = load_counts()
        end = 2 * WEEK + 500
        o = np.full(DAY, end)
        h = np.arange(1, DAY + 1)
        before = features(s)(o, h)
        s.iloc[end + 1 :] = 99999
        np.testing.assert_allclose(before, features(s)(o, h), equal_nan=True)

    def test_metrics(self):
        values = self.client.get("/api/metrics").json()
        for split in ("validation", "test"):
            for m in ("15", "30", "60", "1440"):
                entries = values[split][m]
                self.assertEqual(len(entries), 4)
                self.assertEqual(len({entry["n"] for entry in entries.values()}), 1)
                for entry in entries.values():
                    self.assertGreaterEqual(entry["rmse"], entry["mae"])
