import unittest
import pandas as pd
from qp_rank_diagnostics import diagnose, challenger

class RankingDiagnosticsTest(unittest.TestCase):
    def frame(self):
        return pd.DataFrame(dict(score=[87]*12,return_5d_pct=list(range(12)),return_20d_pct=[20]*12,volatility_annual=[.3]*12,market=['KOSPI']*12,asset_type=['STOCK']*12))
    def test_ties(self):
        self.assertEqual(diagnose(self.frame())['score']['unique'],1)
    def test_discrimination(self):
        r=challenger(self.frame(),'스윙')
        self.assertGreater(r.candidate_score.nunique(),1)
        self.assertTrue(r.candidate_score.between(0,100).all())
        self.assertTrue(r.validation_status.eq('UNVALIDATED').all())
    def test_small_group(self):
        self.assertTrue(challenger(self.frame().head(9),'단기').candidate_score.isna().all())
    def test_missing(self):
        d=self.frame(); d.loc[0,'score']=float('nan')
        self.assertEqual(len(challenger(d,'중기')),11)
if __name__=='__main__': unittest.main()
