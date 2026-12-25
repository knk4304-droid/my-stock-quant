import unittest
from datetime import date, timedelta
from investor_flow_options import OPTIONS, INSTITUTION_OPTIONS, rank

class FlowReleaseTests(unittest.TestCase):
    def setUp(self):
        self.days = [str(date(2026,12,24)-timedelta(days=i)) for i in range(60)
                     if (date(2026,12,24)-timedelta(days=i)).weekday()<5][::-1][-40:]
        self.rows = [dict(symbol=s, date=d, market="KR", final=True, verified=True,
                          foreign_net_krw=j**3, institution_net_krw=inst, turnover_krw=t)
                     for s,inst,t in [('A',900,1000000),('B',800,100000)]
                     for j,d in enumerate(self.days)]

    def calculate(self, option, period):
        return rank(self.rows,self.days,self.days[-1],['A','B'],option,period=period)

    def test_strength_not_absolute_amount(self):
        for p in (1,3,5,10,20):
            for option in OPTIONS+INSTITUTION_OPTIONS:
                result=self.calculate(option,p)
                self.assertEqual(result['status'],'RESEARCH_ONLY')
                self.assertEqual(result['rows'][0]['symbol'],'B')

    def test_invalid_last_session(self):
        for k,v in [('unit','USD'),('asset_type','ETF'),('market','US'),('final',False),
                    ('turnover_krw',True),('foreign_net_krw',None),('institution_net_krw',50000)]:
            original=self.rows[-1]
            self.rows[-1]={**original,k:v}
            for opt in OPTIONS+INSTITUTION_OPTIONS:
                self.assertEqual(self.calculate(opt,5)['status'],'BLOCKED')
            self.rows[-1]=original
