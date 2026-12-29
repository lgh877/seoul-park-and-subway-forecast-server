import sys
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch
from pathlib import Path

import parking1 as p

T = datetime(2026, 12, 28, 10, tzinfo=p.KST)


def row(minutes, value=800, delay=0):
    stamp = T + timedelta(minutes=minutes)
    return dict(source_time=stamp.isoformat(), checked_at=(stamp+timedelta(minutes=delay)).isoformat(),
                available_spaces=value)


class ParkingOne(unittest.TestCase):
    def test_nearest(self):
        rows = [row(-10), row(7), row(-2, 0), row(1, 900, 40), row(32), row(21)]
        best = p.select_rows(rows, T + timedelta(minutes=33))
        self.assertEqual(set(best), {T-p.HOUR, T})
        self.assertEqual(best[T][1]["available"], 800)
        self.assertEqual(best[T][1]["receivedAt"], row(7)["checked_at"])
        self.assertEqual(best[T][1]["observedAt"], T.isoformat())

    def test_edges(self):
        for minute in [-11, -10, 0, 20, 21, 32, 59, 60]:
            self.assertEqual(T in p.select_rows([row(minute)], T+timedelta(minutes=59)),
                             0 <= minute < 60)
        item = dict(row(3), source_time=None)
        self.assertIn(T, p.select_rows([item], T+timedelta(minutes=4)))

    def test_version_isolation(self):
        db = Mock()
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value.data = []
        self.assertIsNone(p.snapshot(db, T, "base_forecasts"))
        self.assertEqual(p.VERSION, "park1-uncapped-v2")
        db.table.return_value.select.return_value.eq.assert_called_once_with(
            "model_version", "park1-uncapped-v2")

    def test_skip_existing(self):
        db, model = Mock(), Mock()
        with patch.object(p, "snapshot", return_value={"origin_ts": T.isoformat()}):
            self.assertFalse(p.publish(db, T, model))
        db.table.assert_not_called()
        model.assert_not_called()

    @unittest.skipUnless(sys.version_info[:2] == (3, 14) and
                         Path("models/park1_uncapped_v2.joblib").exists(), "Python 3.14 and model")
    def test_real_model(self):
        from parking1_model import load
        model = Mock(wraps=load())
        db = Mock()
        query = db.table.return_value.select.return_value.eq.return_value.gte.return_value
        result = query.lte.return_value.lte.return_value.order.return_value.execute.return_value
        previous = None
        for h in range(24):
            origin = T.replace(hour=h)
            result.data = [row((k-10)*60+3) for k in range(-3, h+1)]
            with patch.object(p, "snapshot", side_effect=[None, previous]), \
                 patch.object(p, "holidays", return_value=[]):
                saved = p.build(db, origin+timedelta(minutes=5), model)
            self.assertEqual(model.call_args.kwargs["previous_base"],
                             previous["base_forecasts"] if previous else [])
            self.assertEqual(len(saved["forecasts"]), 6)
            self.assertEqual(saved["observed"], 800)
            previous = saved
        self.assertEqual([x["available"] for x in saved["forecasts"]], [800]*6)

    def test_api(self):
        try:
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest("server environment")
        app = FastAPI()
        p.install(app, lambda: None)
        with patch.object(p, "snapshot", side_effect=[None, None, None, None, None, {"forecasts": [{}]*6, "origin_ts": (T-p.HOUR).isoformat()}]), \
             patch.object(p, "publish", return_value=False) as publish, TestClient(app) as c:
            url = "/api/predict/yeouido_parking1"
            self.assertEqual(c.get(url).status_code, 503)
            response = c.get(url)
            self.assertEqual(response.json()["lot"], 1)
            self.assertNotIn("base_forecasts", response.json())
            self.assertTrue(response.json()["stale"])
            self.assertEqual(response.json()["origin_ts"], (T-p.HOUR).isoformat())
            self.assertEqual(publish.call_count, 2)
