import unittest
from datetime import datetime, timezone

from daily_outcomes import audit, window


class TestOutcomes(unittest.TestCase):
    def test_calendar(self):
        _, opening, target, _ = window('XKRX','2026-12-30',1)
        self.assertEqual(str(opening), '2027-01-04 01:00:00+00:00')
        self.assertEqual(target, '2027-01-04')

    def test_reference(self):
        r = dict(market='KOSPI', ticker='A', period='short', rank='1',
                 recorded_at_utc='2026-12-30T07:00:00+00:00',
                 entry_date='2026-12-30', entry_close='1000',
                 date_1d='2027-01-04', close_1d='1004', return_1d_pct='0.4',
                 date_5d='', close_5d='', return_5d_pct='')
        now = datetime(2027,1,12,tzinfo=timezone.utc)
        g = audit([r,r],now)['groups']
        self.assertEqual(g['1/all']['lost_to_friction'],1)
        self.assertEqual(g['3/all']['unsupported'],1)
        self.assertEqual(g['5/all']['missing'],1)
        self.assertEqual(g['20/all']['pending'],1)
        for change, state in [({'entry_close':'900'},'duplicate_hold'),
                              ({'close_1d':'1020'},'duplicate_hold')]:
            self.assertEqual(audit([r,dict(r,**change)],now)['groups']['1/all'][state],1)
        for change, state in [({'date_1d':'2027-01-05'},'inconsistent'),
                              ({'return_1d_pct':'nan'},'inconsistent'),
                              ({'recorded_at_utc':'2027-01-04T01:00:00Z'},'timing_hold')]:
            self.assertEqual(audit([dict(r,**change)],now)['groups']['1/all'][state],1)
