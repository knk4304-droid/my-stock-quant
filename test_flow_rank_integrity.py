import unittest
from unittest.mock import patch
from investor_flow_rank import rank

class FlowRankIntegrityTests(unittest.TestCase):
    def test_duplicate_and_unsorted_sessions_blocked(self):
        for sessions in (["2026-12-10","2026-12-10","2026-12-14"],["2026-12-11","2026-12-10","2026-12-14"]):
            with patch("investor_flow_rank.discover") as discover:
                self.assertEqual(rank([],sessions,sessions[-1],["A"],period=1)["status"],"BLOCKED")
                discover.assert_not_called()

    def test_institution_excludes_net_selling(self):
        candidates=[dict(symbol="A",institution_net_krw=-1),dict(symbol="B",institution_net_krw=2,institution_strength=.2)]
        with patch("investor_flow_rank.discover",return_value=candidates):
            result=rank([],["2026-12-11","2026-12-14"],"2026-12-14",["A","B"],period=1,option="institution")
            self.assertEqual([r["symbol"] for r in result["rows"]],["B"])


class PercentileIntegrityTest(unittest.TestCase):
    def test_ties_and_empty(self):
        from investor_flow_options import percentile
        rows=[dict(symbol=s,value=v) for s,v in [('A',1),('B',2),('C',2),('D',4)]]
        self.assertEqual(percentile(rows,'value'),{'A':12.5,'B':50.0,'C':50.0,'D':87.5})
        self.assertEqual(percentile([],'value'),{})
