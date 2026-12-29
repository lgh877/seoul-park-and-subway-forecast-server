import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import parking3 as p


class ZeroDelta:
    def predict(self, x):
        return [0.0]


class V2Tests(unittest.TestCase):
    def setUp(self):
        mock = patch.object(p.inputs, "context", return_value=(None, None))
        mock.start()
        self.addCleanup(mock.stop)
        self.at = datetime(2026, 12, 29, 10, tzinfo=p.KST)
        self.rows = [dict(slot=t.isoformat(), seen=t.isoformat(), available=300 + i)
                     for i in range(3) for t in [self.at - timedelta(hours=i)]]
        self.rows.append(dict(slot=(self.at + timedelta(minutes=30)).isoformat(),
                              seen=(self.at + timedelta(minutes=30)).isoformat(),
                              available=500))

    def test_hourly_origin(self):
        with patch.object(p, "model_groups", return_value={h: {"최종 모델": ZeroDelta(), "도로": ZeroDelta()} for h in p.HOURS}):
            out = p.predict(self.rows, self.at + timedelta(minutes=45), set())
        self.assertEqual(out["origin_ts"], self.at.isoformat())
        self.assertEqual(out["observed"], 300)
        self.assertEqual(out["model_variant"], "road")
        self.assertEqual([x["available"] for x in out["forecasts"]], [300] * 6)

    def test_missing_hour_not_filled_with_half_hour(self):
        with self.assertRaises(p.Unavailable):
            p.predict(self.rows[1:], self.at + timedelta(minutes=45), set())

    def test_exclude_closure_only_from_history_after_dec23(self):
        closure = datetime(2026, 12, 23, 18, tzinfo=p.KST)
        abnormal = dict(slot=closure.isoformat(), seen=closure.isoformat(), available=100)
        with patch.object(p, "model_groups", return_value={h: {"최종 모델": ZeroDelta(), "도로": ZeroDelta()} for h in p.HOURS}), \
                patch.object(p, "features", wraps=p.features) as feat:
            p.predict(self.rows + [abnormal], self.at, set())
            self.assertNotIn(closure, feat.call_args.args[0])
            rows = [dict(slot=t.isoformat(), seen=t.isoformat(), available=300)
                    for t in (closure, closure-timedelta(hours=1), closure-timedelta(hours=2))]
            p.predict(rows, closure, set())
            self.assertIn(closure, feat.call_args.args[0])

    @unittest.skipUnless(p.MODEL.exists(), "Install v2 model")
    def test_real_model(self):
        out = p.predict(self.rows, self.at, set())
        self.assertEqual(len(out["forecasts"]), 6)
        self.assertTrue(all(0 <= x["available"] <= p.CAP for x in out["forecasts"]))
        self.assertEqual([p.dt(x["target_ts"]) for x in out["forecasts"]],
                         [self.at + timedelta(hours=h) for h in p.HOURS])


if __name__ == "__main__":
    unittest.main()
