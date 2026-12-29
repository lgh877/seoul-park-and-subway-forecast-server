import unittest
from datetime import datetime, timedelta, timezone
from parking3_inputs import rate, road_values

class Corrections(unittest.TestCase):
    def test_quiet(self):
        a=datetime(2027,1,2,10,tzinfo=timezone(timedelta(hours=9)))
        self.assertEqual(rate(a,a+timedelta(hours=1),set(),None,700),1)
        self.assertEqual(rate(a,a+timedelta(hours=2),set(),None,700),.3)
    def test_year_end(self):
        a=datetime(2026,12,29,10)
        self.assertEqual(rate(a,a+timedelta(hours=1),set(),None,None),.81)
    def test_road(self):
        a=datetime(2026,12,29,10)
        self.assertEqual(road_values(a,a,set())[1],0)
