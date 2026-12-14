import unittest
import pandas as pd
from qp_refresh_r23 import refresh_candidates
class RefreshTests(unittest.TestCase):
    def test_old_pattern_not_inherited(self):
        frame=pd.DataFrame([{'ticker':'005930.KS','entry_judgment':'적극매수','breakout':99,'entry_rr':3}])
        fresh=dict(score=70,close=100,return_5d_pct=1,return_20d_pct=2,volatility_annual=.2,asof_price='2026-12-14')
        rows,failed=refresh_candidates(frame,lambda _:fresh,now='2026-12-14T08:00:00Z')
        self.assertEqual(failed,[])
        for k in ('entry_judgment','breakout','entry_rr'): self.assertTrue(pd.isna(rows.iloc[0][k]))
        rows,failed=refresh_candidates(frame,lambda _:None,now='2026-12-14T08:00:00Z')
        self.assertTrue(rows.empty)
        self.assertEqual(failed,['005930.KS'])

    def test_previous_week_is_rejected(self):
        frame=pd.DataFrame([{'ticker':'005930.KS'}])
        fresh=dict(score=70,close=100,return_5d_pct=1,return_20d_pct=2,volatility_annual=.2,asof_price='2026-12-10')
        rows,failed=refresh_candidates(frame,lambda _:fresh,now='2026-12-14T08:00:00Z')
        self.assertTrue(rows.empty)
        self.assertEqual(failed,['005930.KS'])
