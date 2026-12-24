import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock
from calendar_seed import seed_missing_calendars


class CalendarSeedTest(unittest.TestCase):
    def test_missing_only(self):
        db = MagicMock()
        table = db.table.return_value
        table.select.return_value.in_.return_value.execute.return_value.data = [{"year": 2025}]
        self.assertEqual(seed_missing_calendars(db, datetime(2026, 12, 24, tzinfo=timezone.utc)), [2026])
        rows = table.upsert.call_args.args[0]
        self.assertEqual(rows[0]["document"]["year"], 2026)
        self.assertEqual(table.upsert.call_args.kwargs, {"on_conflict": "year", "ignore_duplicates": True})

    def test_existing_preserved(self):
        db = MagicMock()
        table = db.table.return_value
        table.select.return_value.in_.return_value.execute.return_value.data = [{"year": y} for y in (2025, 2026, 2027)]
        self.assertEqual(seed_missing_calendars(db, datetime(2026, 12, 24, tzinfo=timezone.utc)), [])
        table.upsert.assert_not_called()

    def test_kst_boundary(self):
        db = MagicMock()
        table = db.table.return_value
        table.select.return_value.in_.return_value.execute.return_value.data = []
        self.assertEqual(seed_missing_calendars(db, datetime(2026, 12, 31, 15, tzinfo=timezone.utc)), [2026])
        table.select.return_value.in_.assert_called_once_with("year", [2026, 2027, 2028])
