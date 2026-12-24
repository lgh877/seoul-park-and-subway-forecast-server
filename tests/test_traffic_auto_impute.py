import unittest
from datetime import datetime, timedelta, timezone
from traffic_auto_impute import repair_traffic_rows


class AutoImputeTests(unittest.TestCase):
    def setUp(self):
        self.hours = [datetime(2026, 12, 24, tzinfo=timezone.utc) + timedelta(hours=i) for i in range(7)]

    def test_forward_fill_limit_and_fallback(self):
        rows = {t: {"a": 0, "b": 20} for t in self.hours}
        rows[self.hours[0]]["a"] = 10
        changed, unresolved = repair_traffic_rows(self.hours, rows, {"a": "A", "b": "B"}, lambda t, c: 99, "now")
        self.assertEqual([r["a"] for r in changed], [10, 10, 10, 10, 99, 99])
        self.assertTrue(all(r["b"] == 20 for r in changed))
        self.assertEqual(unresolved, 0)

    def test_no_future_fill_or_invalid_fallback(self):
        rows = {self.hours[1]: {"a": 10}}
        changed, unresolved = repair_traffic_rows(self.hours[:2], rows, {"a": "A"}, lambda t, c: 0, "now")
        self.assertEqual(changed, [])
        self.assertEqual(unresolved, 1)

    def test_partial_repair(self):
        changed, unresolved = repair_traffic_rows(self.hours[:1], {}, {"a": "A", "b": "B"}, lambda t, c: 12 if c == "A" else None, "now")
        self.assertEqual(changed[0]["a"], 12)
        self.assertIsNone(changed[0]["b"])
        self.assertEqual(unresolved, 1)
