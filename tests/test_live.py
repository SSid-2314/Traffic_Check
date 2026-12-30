from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
from fastapi.testclient import TestClient
import live
from api import app


class LiveTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for mock in [
            patch.object(live, "HOME", Path(tmp.name)),
            patch.object(live, "now", return_value=datetime(2026, 12, 30, 10, 10)),
        ]:
            mock.start()
            self.addCleanup(mock.stop)
        self.c = TestClient(app)

    def upload(self, rows, **kwargs):
        return self.c.post(
            "/api/live/upload",
            params={"road": "North", **kwargs},
            content="timestamp,count,speed_kmh\n" + rows,
            headers={"Content-Type": "text/csv"},
        )

    def status(self):
        return self.c.get("/api/live/status?road=North").json()

    def test_latest_by_time(self):
        self.assertEqual(
            self.upload(
                "2026-12-30 10:05,10,20\n2026-12-30 10:00,50,40", free_flow_kmh=50
            ).status_code,
            200,
        )
        self.upload("2026-12-29 10:05,60,60")
        self.assertEqual(self.status()["condition"], "Congested")
        self.assertEqual(self.status()["observed"], 2)
        self.assertTrue(self.status()["fresh"])
        self.assertEqual(self.status()["forecast"][2], 30)
        out = self.upload("2026-12-30 10:05,40,45")
        self.assertEqual(out.json()["replaced"], 1)
        self.assertEqual(self.status()["condition"], "Free flowing")
        self.assertEqual(
            len(self.c.get("/api/live/export?road=North").text.splitlines()), 4
        )

    def test_no_partial_write(self):
        for invalid in (
            "2026-12-30 10:15,1,2",
            "2026-12-30 10:07,2,0",
            "2026-12-30 10:00,1,2",
            "2026-12-30 10:05,10,nan",
            "x,-1,",
        ):
            self.assertEqual(
                self.upload("2026-12-30 10:00,42,18\n" + invalid).status_code, 422
            )
        self.assertEqual(self.c.get("/api/live/roads").json(), [])

    def test_volume_and_stale(self):
        self.upload("2026-12-30 09:50,44,", capacity=50)
        self.assertFalse(self.status()["fresh"])
        self.assertEqual(self.status()["condition"], "High volume")
        self.assertEqual(self.status()["percent"], 88)
        self.assertIsNone(self.status()["recent"][0]["count"])

    def test_post_count_and_timezone(self):
        resp = self.c.post(
            "/api/live/reading",
            json=dict(road="North", timestamp="2026-12-30T04:40:00Z", count=0),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.status()["condition"], "Count only")
        self.assertEqual(self.status()["latest"]["timestamp"], "2026-12-30 10:10")
        self.assertEqual(self.status()["forecast"][0], 0)
        self.assertEqual(self.c.get("/api/live/status?road=South").status_code, 404)

    def test_minimal_csv(self):
        res = self.c.post(
            "/api/live/upload?road=North",
            content="timestamp,count\n2026-12-30 10:10,31",
            headers={"Content-Type": "text/csv"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.status()["latest"]["count"], 31)
