import unittest
import pandas as pd
from qp_refresh_r23 import refresh_candidates
class RefreshTests(unittest.TestCase):
    def test_old_pattern_not_inherited(self):
        frame=pd.DataFrame([{'ticker':'005930.KS','entry_judgment':'적극매수','volume_positive_bars_20':0,'breakout':99,'entry_rr':3}])
        fresh=dict(score=70,close=100,return_5d_pct=1,return_20d_pct=2,volatility_annual=.2,asof_price='2026-12-14')
        rows,failed=refresh_candidates(frame,lambda _:fresh,now='2026-12-14T08:00:00Z')
        self.assertEqual(failed,[])
        for k in ('volume_positive_bars_20','entry_judgment','breakout','entry_rr'): self.assertTrue(pd.isna(rows.iloc[0][k]))
        rows,failed=refresh_candidates(frame,lambda _:None,now='2026-12-14T08:00:00Z')
        self.assertTrue(rows.empty)
        self.assertEqual(failed,['005930.KS'])

    def test_previous_week_is_rejected(self):
        frame=pd.DataFrame([{'ticker':'005930.KS'}])
        fresh=dict(score=70,close=100,return_5d_pct=1,return_20d_pct=2,volatility_annual=.2,asof_price='2026-12-10')
        rows,failed=refresh_candidates(frame,lambda _:fresh,now='2026-12-14T08:00:00Z')
        self.assertTrue(rows.empty)
        self.assertEqual(failed,['005930.KS'])

    def test_refresh_and_entry_rank_fail_closed_together(self):
        from qp_rank_r26 import rank, entry_condition
        frame=pd.DataFrame([
            {'ticker':'005930.KS','entry_judgment':'적극매수','entry_reason':'old buy', 'entry_rr':3},
            {'ticker':'000660.KS','entry_judgment':'매수보류','entry_reason':'old hold'},
            {'ticker':'035420.KS','entry_judgment':'적극매수','entry_reason':'old buy'},
        ])
        common=dict(score=70,close=100,return_5d_pct=1,return_20d_pct=2,volatility_annual=.2,asof_price='2026-12-14')
        def fetch(symbol):
            if symbol=='000660.KS':
                return dict(common,entry_judgment='매수보류',entry_reason='fresh stop risk')
            if symbol=='035420.KS':
                return dict(common,asof_price='2026-12-10')
            return common
        rows,failed=refresh_candidates(frame,fetch,now='2026-12-14T08:00:00Z')
        self.assertEqual(failed,['035420.KS'])
        self.assertEqual(entry_condition(rows).tolist(),['재검증 필요','매수보류'])
        display=rank(rows,'스윙',entry=True)
        self.assertFalse(display['진입조건충족'].any())
        self.assertEqual(display.ticker.tolist(),['000660.KS','005930.KS'])
        self.assertEqual(display.iloc[0]['entry_reason'],'fresh stop risk')
