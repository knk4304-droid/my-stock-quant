import unittest
from investor_flow_discovery import discover

class FlowTest(unittest.TestCase):
    def test_turnaround_and_missing(self):
        dates=["2026-01-05","2026-01-06"]
        rows=[dict(symbol="A",market="KR",date=d,verified=True,final=True,foreign_net_krw=f,institution_net_krw=10,turnover_krw=1000) for d,f in zip(dates,[-20,40])]
        result=discover(rows,dates,1)
        self.assertEqual(result[0]["foreign_change_krw"],60)
        self.assertIn("매수 전환",result[0]["labels"])
        self.assertEqual(discover(rows[:1],dates,1),[])
        self.assertEqual(discover(rows+rows[:1],dates,1),[])
        rows[1]["final"]=False
        self.assertEqual(discover(rows,dates,1),[])
