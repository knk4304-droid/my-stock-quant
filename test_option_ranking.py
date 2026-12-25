import unittest
import pandas as pd
from qp_rank_r26 import option_rank, refresh_priority, option_description
from qp_strategy_menu import ordered_modes

class Ranking(unittest.TestCase):
    def test_order_and_exclusions(self):
        a=dict(ticker='A',score=87,entry_judgment='매수보류',entry_reason='위험',
               return_5d_pct=2,return_20d_pct=5,volatility_annual=.3,rebound=61,pullback=85,breakout=50)
        b=dict(a,ticker='B',score=60,entry_judgment='분할매수',return_5d_pct=5,volatility_annual=.1,rebound=88)
        f=pd.DataFrame([a,b,dict(b,ticker='C',entry_reason='',return_5d_pct=8)])
        for period in ['단기','스윙','중기','장기']:
            for mode in ordered_modes(period):
                ranked=option_rank(f,period,mode)
                self.assertTrue(option_description(period,mode))
                self.assertEqual(list(ranked.ticker),list(refresh_priority(f,period,mode).ticker)[:len(ranked)])
            self.assertEqual(list(option_rank(f,period,'현재매수유망순').ticker),['B'])
            self.assertEqual(option_rank(f,period,'낮은 변동성순').ranking_score.iloc[0],10)
            self.assertEqual(option_rank(f,period,'반등유망순').ranking_score.iloc[0],88)
            self.assertEqual(option_rank(f,period,'최근 5일 수익률순').ranking_score.iloc[0],8)
