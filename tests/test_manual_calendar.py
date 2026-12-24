import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from calendar_utils import ROOT, CalendarUnavailable, calendar_rules, validate_calendar

class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.doc=json.loads((ROOT/'line2_seed_2026.json').read_text())
    def test_flags(self):
        r,l=validate_calendar(self.doc,2026)
        self.assertIn('2026-01-01',r['kr_myeongjeol_dday'])
        self.assertNotIn('2026-01-01',l)
        self.assertIn('2026-02-17',l)
        self.assertIn('2026-09-24',r['retail_closed_dates'])
        self.assertIn('2026-10-05',r['kr_holidays'])
    def test_all_seeds(self):
        for year, count, festival_count in [(2023,18,8),(2024,20,8),(2025,20,9),(2026,21,7)]:
            doc=json.loads((ROOT/f'line2_seed_{year}.json').read_text())
            r,l=validate_calendar(doc,year)
            self.assertEqual(len(r['kr_holidays']),count)
            self.assertEqual(len(r['kr_myeongjeol']),festival_count)
            self.assertNotIn(f'{year}-01-01',l)
            self.assertEqual(l,r['kr_myeongjeol']-r['kr_new_year_day'])
    def test_new_year_rejected(self):
        self.doc['festivals'][0]['holiday_dates'].append('2026-01-01')
        with self.assertRaises(ValueError): validate_calendar(self.doc,2026)
    def test_review(self):
        self.doc['reviewed']=False
        with self.assertRaises(ValueError): validate_calendar(self.doc,2026)
    def test_duplicate(self):
        self.doc['holidays'].append(self.doc['holidays'][0])
        with self.assertRaises(ValueError): validate_calendar(self.doc,2026)
    def test_missing(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'CALENDAR_DIR':d,'CALENDAR_SOURCE':'file'}):
            with self.assertRaises(CalendarUnavailable): calendar_rules([2027],line2=True)
    def test_override(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'CALENDAR_DIR':d,'CALENDAR_SOURCE':'file'}):
            self.doc['holidays'].append({'date':'2026-12-24','name':'테스트 휴일'})
            Path(d,'2026.json').write_text(json.dumps(self.doc))
            for line2 in (False,True):
                r,_=calendar_rules([2026],line2=line2)
                self.assertIn('2026-12-24',r['kr_holidays'])
    def test_legacy(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'CALENDAR_DIR':d,'CALENDAR_SOURCE':'file'}):
            r,_=calendar_rules([2026],{'kr_holidays':['2026-01-01']})
            self.assertEqual(r['kr_holidays'],{'2026-01-01'})
if __name__=='__main__': unittest.main()
