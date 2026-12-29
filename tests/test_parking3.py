import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import parking3 as p
import parking_crawler as c


class Lot3Tests(unittest.TestCase):
    def setUp(self):
        self.t = datetime(2026, 12, 28, 10, 0, tzinfo=p.KST)
        self.rows = [dict(slot=t.isoformat(), seen=t.isoformat(), available=300+i)
                     for i in range(3) for t in [self.t-timedelta(hours=i)]]

    def test_missing_or_delayed(self):
        with self.assertRaises(p.Unavailable):
            p.predict(self.rows[:2], self.t, set())
        self.rows[-1]["seen"] = (self.t+timedelta(seconds=30)).isoformat()
        with self.assertRaises(p.Unavailable):
            p.predict(self.rows, self.t+timedelta(minutes=1), set())

    def test_stale(self):
        with self.assertRaises(p.Unavailable):
            p.predict(self.rows, self.t+timedelta(hours=1), set())

    def test_features(self):
        x = p.features({p.dt(r['slot']): r['available'] for r in self.rows}, self.t, 3, {"2026-12-28"})
        self.assertEqual(list(x.columns), p.FEATURES)
        self.assertEqual(x.iloc[0, :3].tolist(), [300, -1, -2])
        self.assertEqual(x.iloc[0, 7:13].tolist(), [-1]*6)
        self.assertEqual(x.iloc[0]["목표공휴일"], 1)

    def test_portal(self):
        html = """<table><tr><th>주차장명</th><th>주차가능 대수</th><th>주차구획수</th></tr>
        <tr><th>여의도1주차장</th><td>400</td><td>462</td></tr>
        <tr><th>여의도3주차장</th><td>318</td><td>785</td></tr></table>"""
        html = '<b class="time-tit"></b><i class="time-txt">09:59:00 AM KST</i>' + html
        self.assertEqual([r["available_spaces"] for r in c.parse(html, self.t)], [400, 318])
        self.assertEqual(c.parse(html.replace('318', '789'), self.t)[1]["available_spaces"], 789)
        self.assertIsNone(c.parse(html.replace('318', '-'), self.t)[1]["available_spaces"])
        with self.assertRaises(ValueError):
            c.parse(html, self.t + timedelta(minutes=11))
        midnight = self.t.replace(hour=0, minute=1)
        rows = c.parse(html.replace("09:59:00 AM", "11:59:00 PM"), midnight)
        self.assertEqual(p.dt(rows[0]["source_time"]).day, 27)

    def test_retry_partial(self):
        first = [{"lot_id": "yeouido_1", "available_spaces": 0}]
        both = first + [{"lot_id": "yeouido_3", "available_spaces": 200}]
        with patch.object(c, 'datetime', wraps=datetime) as clock, patch.object(c.time, "sleep"), \
             patch.object(c, "save", return_value=1) as write, \
             patch.object(c, "fetch", side_effect=[(first, self.t), (both, self.t)]):
            clock.now.return_value = self.t
            c.collect(None, 2)
            self.assertEqual(write.call_count, 2)
            self.assertEqual([r["lot_id"] for r in write.call_args.args[1]], ["yeouido_3"])
            clock.now.return_value = self.t + timedelta(minutes=11)
            with self.assertRaises(RuntimeError):
                c.collect(None)
            self.assertEqual(write.call_count, 2)

    def test_current(self):
        app = FastAPI()
        p.install(app, lambda: None)
        with patch.object(p, 'history') as history, TestClient(app) as client:
            history.return_value = [dict(self.rows[0], available=0)]
            for lot in (1, 3):
                result = client.get(f"/api/predict/yeouido_parking{lot}/current")
                self.assertEqual(result.json()["observed"], 0)
                self.assertEqual(history.call_args.args[1], f"yeouido_{lot}")
            history.return_value = []
            self.assertEqual(client.get("/api/predict/yeouido_parking1/current").status_code, 503)

    @unittest.skipUnless(p.MODEL.exists(), "Install the lot 3 bundle for the inference test")
    def test_api(self):
        app = FastAPI()
        p.install(app, lambda: None)
        with patch.object(p, 'recent', return_value=self.rows), patch.object(p, 'holidays', return_value=set()), \
             patch.object(p, 'datetime', wraps=datetime) as clock, TestClient(app) as client:
            clock.now.return_value = self.t
            response = client.get('/api/predict/yeouido_parking3')
            self.assertEqual(response.status_code, 200)
            out = response.json()
            self.assertEqual(out["model_variant"], "base_only")
            self.assertEqual([r['hours_ahead'] for r in out['forecasts']], [1, 2, 3, 4, 5, 6])
            for r in out['forecasts']:
                self.assertEqual(p.dt(r['target_ts']), self.t+timedelta(hours=r['hours_ahead']))
                self.assertTrue(0 <= r['available'] <= 785)
            clock.now.return_value = self.t + timedelta(hours=2)
            self.assertEqual(client.get('/api/predict/yeouido_parking3').status_code, 503)
