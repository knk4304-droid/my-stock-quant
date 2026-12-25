import unittest
from datetime import datetime,timezone
import daily_quality as d

class DailyQualityTest(unittest.TestCase):
    def setUp(self):
        d.issues.clear()
        d.metrics.clear()
        d.previous={}

    def test_holiday_and_intraday(self):
        for m in ('KR','US'):
            self.assertEqual(d.expected(m,datetime(2026,12,26,4,tzinfo=timezone.utc))[0],'2026-12-24')
        self.assertEqual(d.expected('KR',datetime(2026,12,28,1,tzinfo=timezone.utc))[0],'2026-12-24')

    def test_invalid(self):
        r=dict(symbol='A',score=50,close=1,open=2,high=1,low=.5)
        d.check('KR',[r,r],lambda x:False)
        self.assertEqual(len(d.issues),2)
        d.receipt('KR',2,10)
        self.assertEqual(len(d.issues),3)
        self.assertIsNone(d.number(float('nan')))

    def test_change(self):
        d.previous={'metrics':{'US':{'hold':.4,'count':20}}}
        d.check('US',[dict(symbol=str(j),score=50,close=10) for j in range(20)],lambda x:True)
        self.assertEqual(len(d.issues),2)
