import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from traffic_ui import TrafficSnapshots, KST, next_refresh


class Query:
    def __init__(self):
        self.calls = 0
        self.fail = set()
    def table(self, name):
        self.name = name
        return self
    def select(self, *a): return self
    def lte(self, *a): return self
    def order(self, *a, **kw): return self
    def limit(self, *a): return self
    def execute(self):
        self.calls += 1
        if self.name in self.fail: raise RuntimeError('offline')
        return SimpleNamespace(data=[{'ts':'2026-12-24T02:00:00+00:00', 'a':0, 'b':float('inf')}])


class Tests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,24,12,10,tzinfo=KST)
        self.db = Query()
        config = {g:{'traffic_table':g,'db_to_model_col':{'a':'C-07_유입','b':'other'}} for g in ('yeouido','gangnam')}
        self.ui = TrafficSnapshots(config, lambda:self.db, lambda t:t.replace(minute=0,second=0,microsecond=0)-timedelta(hours=1), lambda:self.now)
    def test_snapshot(self):
        self.assertEqual(self.ui.snapshot()['status'],'loading')
        self.ui.refresh()
        for _ in range(10):
            r=self.ui.snapshot()['regions']['yeouido']
            self.assertEqual(r['latest_traffic_sample'],{'C-07_유입':0,'other':None})
            self.assertFalse(r['stale'])
        self.assertEqual(self.db.calls,2)
    def test_failure(self):
        self.ui.refresh(); self.db.fail.add('yeouido'); self.ui.refresh()
        r=self.ui.snapshot()
        self.assertEqual(r['status'],'partial')
        self.assertTrue(r['regions']['yeouido']['stale'])
        self.assertEqual(r['regions']['yeouido']['latest_traffic_sample']['C-07_유입'],0)
    def test_slots(self):
        for minute, expected in [(10,15),(15,45),(44,45),(45,15)]:
            self.assertEqual(next_refresh(self.now.replace(minute=minute)).minute,expected)
    def test_overlap(self):
        self.ui.refresh_lock.acquire()
        try: self.ui.refresh()
        finally: self.ui.refresh_lock.release()
        self.assertEqual(self.db.calls,0)
    def test_age(self):
        self.ui.refresh(); self.now += timedelta(hours=1)
        self.assertTrue(self.ui.snapshot()['regions']['gangnam']['stale'])
