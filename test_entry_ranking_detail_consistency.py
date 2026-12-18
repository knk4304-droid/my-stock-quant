import unittest
import pandas as pd
from qp_rank_r26 import rank, entry_condition, detail_alignment

def sample():
    return pd.DataFrame([
        dict(ticker='hot',score=98,return_5d_pct=4,return_20d_pct=30,volatility_annual=.3,entry_judgment='매수보류',entry_reason='손절 거리'),
        dict(ticker='ok',score=60,return_5d_pct=2,return_20d_pct=6,volatility_annual=.2,entry_judgment='분할매수',entry_reason='기존 진입 조건 충족'),
        dict(ticker='outside',score=90,return_5d_pct=8,return_20d_pct=10,volatility_annual=.3,entry_judgment='적극매수',entry_reason='기존 진입 조건 충족'),
        dict(ticker='watch',score=93,return_5d_pct=3,return_20d_pct=20,volatility_annual=.3,entry_judgment='관망',entry_reason='추가 확인'),
        dict(ticker='missing',score=96,return_5d_pct=3,return_20d_pct=20,volatility_annual=.3,entry_judgment='적극매수',entry_reason=''),
    ])

class EntryTests(unittest.TestCase):
    def test_existing_hold_not_promoted(self):
        frame=rank(sample(),'단기',entry=True)
        self.assertEqual(frame.ticker.tolist()[0],'ok')
        self.assertEqual(frame.loc[frame['진입조건충족'],'ticker'].tolist(),['ok'])
        statuses=frame.set_index('ticker')['진입상태'].to_dict()
        self.assertEqual(statuses,{'ok':'진입 조건 충족','watch':'추가 관찰 필요','outside':'추가 관찰 필요','hot':'매수보류','missing':'재검증 필요'})
    def test_no_entry_is_not_forced(self):
        frame=rank(sample().query("ticker != 'ok'"),'스윙',entry=True)
        self.assertFalse(frame['진입조건충족'].any())
    def test_missing_judgment_fails_closed(self):
        self.assertEqual(set(entry_condition(sample().drop(columns=['entry_judgment']))),{'재검증 필요'})
    def test_baseline_unchanged(self):
        frame=rank(sample(),'단기')
        self.assertEqual(frame.ticker.iloc[0],'hot')
        self.assertAlmostEqual(frame.ranking_score.iloc[0],.5*98+.8*4-12*.3)
    def test_exact_detail_symbol_date(self):
        row={'ticker':'005930.KS','asof_price':'2026-12-17','close':179000.0}
        report={'조회 티커':'005930.KS','기준일':'2026-12-17','기준 종가':179000.0}
        self.assertTrue(detail_alignment(row,report)[0])
        self.assertFalse(detail_alignment(row,{**report,'조회 티커':'005930.KQ'})[0])
        self.assertFalse(detail_alignment(row,{**report,'기준일':'2026-12-16'})[0])
        self.assertFalse(detail_alignment(row,{**report,'기준일':None})[0])
        self.assertFalse(detail_alignment(row,{**report,'기준 종가':float('nan')})[0])
        ok,msg=detail_alignment(row,{**report,'기준 종가':174000.0})
        self.assertTrue(ok)
        self.assertIn('179,000.0000',msg)
        self.assertIn('174,000.0000',msg)

if __name__=='__main__':
    unittest.main()
