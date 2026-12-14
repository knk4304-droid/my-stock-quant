import unittest
import numpy as np
import pandas as pd
from qp_rank_r26 import rank
from market_batch_v90 import technical_score

class RankingPrecisionTests(unittest.TestCase):
    def test_raw_precision(self):
        d=pd.DataFrame(dict(ticker=['A','Z'],score=[87,87],return_5d_pct=[2,2.01],return_20d_pct=[20,20],volatility_annual=[.3,.3]))
        out=rank(d,'스윙')
        self.assertEqual(out.ticker.tolist(),['Z','A'])
        self.assertEqual(out['추천 참고점수'].nunique(),1)
    def test_continuous_challenger(self):
        def history(rate):
            c=100*np.exp(np.arange(90)*rate)
            return pd.DataFrame(dict(Open=c,High=c*1.01,Low=c*.99,Close=c,Volume=10000),index=pd.date_range('2026-01-01',periods=90))
        a,b=technical_score(history(.009)),technical_score(history(.012))
        self.assertEqual(a['score'],87)
        self.assertEqual(b['score'],87)
        self.assertNotEqual(a['continuous_score_challenger'],b['continuous_score_challenger'])

    def test_overheated_entry_reason(self):
        from qp_patterns import features
        c=100+np.arange(90)*2.+np.sin(np.arange(90)*2)*2
        h=pd.DataFrame(dict(Close=c,High=c*1.01,Low=c*.99,Volume=10000))
        out=features(h)
        self.assertEqual(out['entry_judgment'],'매수보류')
        self.assertIn('RSI 75 이상',out['entry_reason'])
        self.assertGreaterEqual(out['entry_rsi'],75)
