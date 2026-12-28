import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
import parking_crawler as c


class TimingTests(unittest.TestCase):
    def test_late_start_waits_without_backdating(self):
        start = datetime(2026, 12, 28, 17, 17, tzinfo=c.KST)
        target = start.replace(minute=30)
        rows = [{'lot_id': lot, 'available_spaces': value}
                for lot, value in zip(c.LOTS.values(), [0, 464])]
        with patch.object(c, 'datetime', wraps=datetime) as clock, \
             patch.object(c.time, 'sleep') as sleep, \
             patch.object(c, 'fetch', return_value=(rows, target)), \
             patch.object(c, 'save', return_value=2) as save:
            clock.now.return_value = start
            sleep.side_effect = lambda seconds: setattr(clock.now, 'return_value', target)
            c.collect(None)
            sleep.assert_called_once_with(780)
            self.assertEqual([r['ts'] for r in save.call_args.args[1]], [target.isoformat()]*2)

    def test_response_after_deadline_is_not_saved(self):
        start = datetime(2026, 12, 28, 17, 9, tzinfo=c.KST)
        with patch.object(c, 'datetime', wraps=datetime) as clock, \
             patch.object(c, 'fetch', return_value=([], start+timedelta(minutes=2))), \
             patch.object(c, 'save') as save:
            clock.now.return_value = start
            with self.assertRaises(RuntimeError):
                c.collect(None)
            save.assert_not_called()

    def test_distinct_rows(self):
        now = datetime(2026, 12, 28, 17, 2, tzinfo=c.KST)
        html = '''<b class="time-tit"></b><i class="time-txt">05:02:00 PM KST</i>
        <table><thead><tr><th>주차장명</th><th>주차가능대수</th></tr></thead>
        <tbody><tr><td>여의도1주차장</td><td>464</td></tr>
        <tr><td>여의도3주차장</td><td>318</td></tr></tbody></table>'''
        self.assertEqual([r['available_spaces'] for r in c.parse(html, now)], [464, 318])

if __name__ == '__main__':
    unittest.main()
