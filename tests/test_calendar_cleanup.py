import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock
from calendar_cleanup import prune_expired_calendars

class CalendarCleanupTest(unittest.TestCase):
    def test_year_boundary(self):
        for hour, cutoff in [(14, 2025), (15, 2026)]:
            db = MagicMock()
            prune_expired_calendars(db, datetime(2026,12,31,hour,tzinfo=timezone.utc))
            db.table.assert_called_once_with("annual_calendars")
            db.table.return_value.delete.return_value.lt.assert_called_once_with("year", cutoff)
            db.table.return_value.delete.return_value.lt.return_value.execute.assert_called_once()

    def test_naive_rejected(self):
        db = MagicMock()
        with self.assertRaises(ValueError):
            prune_expired_calendars(db, datetime(2027,1,1))
        db.table.assert_not_called()
