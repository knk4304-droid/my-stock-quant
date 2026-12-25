import unittest
import pandas as pd
from qp_daily_integrity import contiguous_daily_bars,verified_marker
from qp_quote_limits import failure_category

class DailyIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.days=pd.bdate_range('2026-08-01',periods=80)
        self.frame=pd.DataFrame({'Close':100.,'High':101.,'Low':99.,'Volume':1000},index=self.days)
    def check(self,d):
        return contiguous_daily_bars(d,self.days,zone='Asia/Seoul')
    def test_normal_complete(self):
        self.assertEqual(len(self.check(self.frame)),80)
    def test_interior_missing_and_latest_missing_distinguished(self):
        with self.assertRaisesRegex(ValueError,'incomplete completed-session history'):self.check(self.frame.drop(self.days[-2]))
        with self.assertRaisesRegex(ValueError,'latest completed session missing'):self.check(self.frame.drop(self.days[-1]))
        self.assertEqual(failure_category('ValueError: incomplete completed-session history'),'history_gap')
        self.assertEqual(failure_category('ValueError: latest completed session missing'),'stale_session')
    def test_null_and_duplicate_rows_blocked(self):
        d=self.frame.copy();d.loc[self.days[-2],'Close']=float('nan')
        with self.assertRaisesRegex(ValueError,'incomplete'):self.check(d)
        with self.assertRaisesRegex(ValueError,'incomplete'):self.check(pd.concat([self.frame,self.frame.iloc[[-2]]]))
    def test_malformed_price_rejected(self):
        d=self.frame.copy();d.loc[self.days[-3],'Close']=150
        with self.assertRaisesRegex(ValueError,'incomplete'):self.check(d)
    def test_older_gap_truncates_before_ema_and_weekend_ignored(self):
        d=self.frame.drop(self.days[2])
        self.assertEqual(len(self.check(d)),77)
        extra=pd.DataFrame({'Close':[100.],'High':[101.],'Low':[99.],'Volume':[1000]},index=[pd.Timestamp('2026-08-01')])
        self.assertEqual(len(self.check(pd.concat([self.frame,extra]))),80)
    def test_legacy_marker(self):
        self.assertEqual(verified_marker(pd.DataFrame({'score':[1,2]})).tolist(),[False,False])
        self.assertEqual(verified_marker(pd.DataFrame({'session_history_verified':[True,'True',False,None,'1']})).tolist(),[True,True,False,False,False])

    def test_current_saved_requires_marker_and_session(self):
        import importlib.util
        if not importlib.util.find_spec('exchange_calendars'):
            self.skipTest('exchange calendar package unavailable')
        from qp_discovery_r25 import current_verified_prices
        common=dict(score=80,close=100,return_5d_pct=2,return_20d_pct=5,volatility_annual=.2,asof_price='2026-12-23',scanned_at_utc='2026-12-23T22:00:00Z',session_history_verified=True)
        d=pd.DataFrame([dict(common,ticker='AAPL'), dict(common,ticker='OLD',asof_price='2026-12-22'),dict(common,ticker='NOMARK',session_history_verified=False),dict(common,ticker='EARLY',scanned_at_utc='2026-12-23T20:59:00Z'),dict(common,ticker='005930.KS',scanned_at_utc='2026-12-23T08:00:00Z')])
        out=current_verified_prices(d,'2026-12-24T00:00:00Z')
        self.assertEqual(out.ticker.tolist(),['AAPL','005930.KS'])

    def test_krx_confirmed_closure_calendar_and_latest(self):
        import importlib.util
        if not importlib.util.find_spec('exchange_calendars'):
            self.skipTest('exchange calendar package unavailable')
        from qp_daily_integrity import calendar_sessions
        from qp_current_gate_r60 import latest_completed_session,completed_bars
        s=calendar_sessions('XKRX','2026-07-16','2026-07-20')
        self.assertNotIn('2026-07-17',list(s.strftime('%Y-%m-%d')))
        self.assertEqual(str(latest_completed_session('005930.KS','2026-07-17T09:00:00Z')),'2026-07-16')
        self.assertIn('2026-07-17',list(calendar_sessions('XNYS','2026-07-16','2026-07-20').strftime('%Y-%m-%d')))
        d=pd.DataFrame({'Close':[100.,101.,102.]},index=pd.to_datetime(['2026-07-16','2026-07-17','2026-07-20']))
        self.assertEqual(list(completed_bars(d,'005930.KS','2026-07-20T09:00:00Z').index.strftime('%Y-%m-%d')),['2026-07-16','2026-07-20'])
