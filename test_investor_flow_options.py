import unittest
from datetime import date,timedelta
from investor_flow_options import OPTIONS,INSTITUTION_OPTIONS,append_options,rank

class FlowOptionsTest(unittest.TestCase):
    def test_preserve(self):
        old=("종합점수순","현재매수유망순")
        self.assertEqual(append_options(old),old+OPTIONS+INSTITUTION_OPTIONS)
        self.assertEqual(append_options(old+OPTIONS+INSTITUTION_OPTIONS),old+OPTIONS+INSTITUTION_OPTIONS)
    def test_rank_and_gates(self):
        sessions=[str(date(2026,1,1)+timedelta(days=i)) for i in range(10)]
        rows=[dict(symbol="A",market="KR",verified=True,final=True,date=d,foreign_net_krw=i*i*i,institution_net_krw=10,turnover_krw=1000) for i,d in enumerate(sessions)]
        for option in (*OPTIONS,*INSTITUTION_OPTIONS):
            result=rank(rows,sessions,sessions[-1],["A"],option)
            self.assertEqual(result["status"],"RESEARCH_ONLY")
            self.assertEqual(result["rows"][0]["symbol"],"A")
        self.assertEqual(rank(rows,sessions,"2026-01-11",["A"],OPTIONS[0])["status"],"BLOCKED")
        self.assertEqual(rank(rows,sessions,sessions[-1],["A","B"],OPTIONS[0])["status"],"BLOCKED")
        self.assertEqual(rank(rows[:-1],sessions,sessions[-1],["A"],OPTIONS[0])["status"],"BLOCKED")
