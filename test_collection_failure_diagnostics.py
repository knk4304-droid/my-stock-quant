"""Scanner recovery tests: no provider calls or actual orders."""
import unittest
from unittest.mock import patch, Mock
import pandas as pd

import market_batch_v90 as batch
from qp_scan_rotation_r63 import choose, record_attempts


def catalog():
    return pd.DataFrame([('AAA','A','NASDAQ','STOCK'),('BBB','B','NASDAQ','STOCK'),
                         ('CCC','C','NASDAQ','STOCK'),('005930.KS','Samsung','KOSPI','STOCK'),
                         ('000660.KS','SK','KOSPI','STOCK'),('069500.KS','ETF','KR ETF','ETF')],
                        columns=batch.COLS)


class VolumeEvidenceTests(unittest.TestCase):
    def test_volume_is_not_imputed(self):
        import numpy as np
        import pandas as pd
        from market_batch_v90 import technical_score
        c=np.r_[np.repeat(8200.,10),np.repeat(8200.4189,55)]
        f=pd.DataFrame(dict(High=c,Low=c,Close=c,Volume=0.),index=pd.bdate_range(end='2026-12-30',periods=65))
        self.assertEqual(technical_score(f)['volume_positive_bars_20'],0)
        f.iloc[-1,-1]=10
        self.assertEqual(technical_score(f)['volume_positive_bars_20'],1)
        f.iloc[-1,-1]=np.nan
        self.assertNotIn('volume_positive_bars_20',technical_score(f))
        self.assertNotIn('volume_positive_bars_20',technical_score(f.drop(columns='Volume')))


class ScannerRecovery(unittest.TestCase):
    def test_attempted_failure_rotates_and_does_not_change_success_timestamp(self):
        cat=catalog()
        first,_,_=choose(cat,pd.DataFrame(),{},3)
        state=record_attempts({},cat,first.ticker,pd.Timestamp('2026-12-17T12:00:00Z'))
        next_rows,_,_=choose(cat,pd.DataFrame(),state,3)
        self.assertNotIn('AAA',set(next_rows.ticker))
        self.assertIn('BBB',set(next_rows.ticker))
        self.assertIn('005930.KS',set(next_rows.ticker))
        self.assertNotIn('scanned_at_utc',state)

    def test_same_workflow_no_duplicate_and_deferred_still_eligible(self):
        cat=catalog()
        first,_,_=choose(cat,pd.DataFrame(),{},3,run_id='run1')
        actual=list(first.ticker)[:2]
        state=record_attempts({},cat,actual,'2026-12-17T12:00:00Z',run_id='run1')
        second,_,_=choose(cat,pd.DataFrame(),state,6,run_id='run1')
        self.assertFalse(set(actual)&set(second.ticker))
        self.assertIn(str(first.ticker.iloc[2]),set(second.ticker))
        new,_,_=choose(cat,pd.DataFrame(),state,6,run_id='run2')
        self.assertEqual(len(new),len(cat))
        state=record_attempts(state,cat,second.ticker,'2026-12-17T12:01:00Z',run_id='run1')
        self.assertTrue(choose(cat,pd.DataFrame(),state,6,run_id='run1')[0].empty)

    def test_real_calendar_ignores_dec18_partial_korean_session(self):
        from qp_current_gate_r60 import completed_bars, has_current_price
        now=pd.Timestamp('2026-12-18T00:05:00Z')
        history=pd.DataFrame({'Close':[100.0,110.0]},index=pd.DatetimeIndex(
            ['2026-12-17T09:00:00+09:00','2026-12-18T09:00:00+09:00']))
        completed=completed_bars(history,'005930.KS',now)
        self.assertEqual(len(completed),1)
        self.assertEqual(completed.Close.iloc[-1],100.0)
        self.assertTrue(has_current_price('005930.KS','2026-12-17',now))
        self.assertFalse(has_current_price('005930.KS','2026-12-18',now))
        self.assertTrue(has_current_price('AAPL','2026-12-17',now))

    def test_market_metrics_deferred_not_failure(self):
        cat=catalog()
        result=batch.market_receipt_rates(cat,['AAA','BBB','005930.KS'],
                                          [{'market':'NASDAQ'}])
        self.assertEqual(result['NASDAQ'],{'planned':3,'attempted':2,'succeeded':1,'failed':1,
                                         'deferred':1,'receipt_pct':50.0})
        self.assertIsNone(result['KR ETF']['receipt_pct'])
        self.assertEqual(result['KOSPI']['failed'],1)

    def test_etf_listing_only_valid_symbols_and_names(self):
        response=Mock()
        import json
        response.content=json.dumps({'resultCode':'success','result':{'etfItemList':[
            {'itemcode':'123456','itemname':'국내 ETF'},
            {'itemcode':'654321','itemname':'ETF overseas'},
            {'itemcode':'1','itemname':'Bad'},
            {'itemcode':'333333','itemname':None},
            {'itemcode':'999999','itemname':'   '}]}},ensure_ascii=False).encode('cp949')
        with patch.object(batch.requests,'get',return_value=response) as getter:
            self.assertEqual(batch.kr_etf_listings(),
                [('123456.KS','국내 ETF','KR ETF','ETF'),('654321.KS','ETF overseas','KR ETF','ETF')])
            self.assertEqual(getter.call_args.kwargs['timeout'],15)
        response.content=b'{"resultCode":"success","result":{"etfItemList":{}}}'
        with patch.object(batch.requests,'get',return_value=response):
            self.assertEqual(batch.kr_etf_listings(),[])

    def test_failed_primary_does_not_disable_etf_listing(self):
        import sys, types
        failing=Mock()
        failing.get_market_ticker_list.side_effect=RuntimeError('auth missing')
        with patch.dict(sys.modules,{'pykrx':types.SimpleNamespace(stock=failing),
                                     'FinanceDataReader':types.SimpleNamespace(StockListing=Mock(side_effect=RuntimeError('provider unavailable')))}):
            with patch.object(batch,'kr_etf_listings',return_value=[('123456.KS','ETF','KR ETF','ETF')]):
                result=batch.kr_listings()
        self.assertIn('123456.KS',set(result.ticker))
        self.assertIn('069500.KS',set(result.ticker))

    def test_partial_kr_stock_listing_and_etf_recover_independently(self):
        import sys, types
        from datetime import date
        stock=Mock()
        stock.get_market_ticker_list.side_effect=lambda day, market: ['005930'] if market=='KOSPI' else []
        stock.get_market_ticker_name.return_value='Samsung'
        stock.get_etf_ticker_list.side_effect=RuntimeError('auth unavailable')
        fdr=Mock()
        fdr.StockListing.side_effect=lambda kind: (
            pd.DataFrame({'Code':['000660','123456','666666'], 'Market':['KOSPI','KOSDAQ','KONEX'],
                          'Name':['not needed','Kosdaq company','not supported']})
            if kind=='KRX' else pd.DataFrame({'Symbol':['012345','234567','bad','777777'],
                                             'Name':['ETF','Other ETF','bad',None]}))
        with patch.dict(sys.modules, {'pykrx':types.SimpleNamespace(stock=stock),'FinanceDataReader':fdr}):
            with patch('qp_current_gate_r60.latest_completed_session', return_value=date(2026,12,21)), patch.object(batch,'kr_etf_listings',return_value=[]):
                result=batch.kr_listings().set_index('ticker')
        self.assertIn('005930.KS',result.index)
        self.assertEqual(result.at['123456.KQ','market'],'KOSDAQ')
        self.assertEqual(result.at['012345.KS','asset_type'],'ETF')
        self.assertNotIn('000660.KS',result.index)
        self.assertNotIn('777777.KS',result.index)
        self.assertEqual(stock.get_market_ticker_list.call_count,2)
        self.assertEqual([c.args[0] for c in fdr.StockListing.call_args_list],['KRX','ETF/KR'])

    def test_etf_partial_krx_and_naver_recover_and_deduplicate(self):
        import sys, types
        from datetime import date
        stock=Mock()
        stock.get_market_ticker_list.side_effect=RuntimeError('auth unavailable')
        stock.get_etf_ticker_list.return_value=['069500','069500','0132D0']
        stock.get_etf_ticker_name.side_effect=lambda t: 'KODEX 200' if t=='069500' else 'KoAct Kculture'
        fdr=Mock()
        fdr.StockListing.side_effect=lambda kind: (
            pd.DataFrame(columns=['Code','Name','Market']) if kind=='KRX' else
            pd.DataFrame({'Symbol':['069500','0023A0','122630','123310','garbage'],
                          'Name':['KODEX 200','SOL quantum','KODEX 레버리지','TIGER 인버스','bad']}))
        with patch.dict(sys.modules, {'pykrx':types.SimpleNamespace(stock=stock),'FinanceDataReader':fdr}):
            with patch('qp_current_gate_r60.latest_completed_session', return_value=date(2026,12,21)), patch.object(batch,'kr_etf_listings',return_value=[('069500.KS','KODEX 200','KR ETF','ETF')]):
                result=batch.kr_listings()
        info=result.attrs['kr_etf_listing']
        from qp_universe_r18 import eligible
        self.assertIn('0132D0.KS',set(result.ticker))
        self.assertIn('0023A0.KS',set(result.ticker))
        self.assertNotIn('122630.KS',set(eligible(result).ticker))
        self.assertNotIn('123310.KS',set(eligible(result).ticker))
        self.assertEqual(info['source_unique_counts'],{'pykrx':2,'naver':1,'fdr_naver_adapter':4})
        self.assertEqual(info['listed_unique'],5)
        self.assertEqual(info['alphanumeric_listed'],2)
        self.assertTrue(info['partial_or_unavailable'])
        self.assertFalse(info['whole_market_verified'])
        self.assertFalse(info['pension_eligibility_verified'])
        self.assertEqual(info['excluded_by_current_risk_policy'],2)
        self.assertEqual(info['named_inverse_including_double'],1)
        self.assertEqual(info['named_leveraged_other'],1)

    def test_partial_etf_refresh_preserves_prior_identity_and_does_not_overwrite_risk(self):
        import tempfile
        from pathlib import Path
        prior=pd.DataFrame([('0132D0.KS','KoAct Kculture','KR ETF','ETF'),
                            ('122630.KS','KODEX 레버리지','KR ETF','ETF'),
                            ('777777.KS','Risk 레버리지','KR ETF','ETF')], columns=batch.COLS)
        fresh=pd.DataFrame([('0132D0.KS','wrong generic stock','KOSPI','STOCK'),
                            ('122630.KS','wrong generic stock','KOSPI','STOCK'),
                            ('777777.KS','ambiguous renamed ETF','KR ETF','ETF')],
                           columns=batch.COLS)
        fresh.attrs['kr_etf_listing']={'listed_unique':1,'eligible_for_quote_scan_only':1}
        with tempfile.TemporaryDirectory() as tmp, patch.object(batch,'DATA',Path(tmp)):
            prior.to_csv(Path(tmp)/'catalog.csv',index=False)
            with patch.object(batch,'us_listings',return_value=pd.DataFrame(columns=batch.COLS)), patch.object(batch,'kr_listings',return_value=fresh):
                actual=batch.load_catalog().set_index('ticker')
        self.assertEqual(actual.at['0132D0.KS','market'],'KR ETF')
        self.assertNotIn('122630.KS',actual.index)
        self.assertNotIn('777777.KS',actual.index)
        self.assertEqual(actual.attrs['kr_etf_listing']['prior_catalog_candidates'],3)
        self.assertTrue(actual.attrs['kr_etf_listing']['smaller_than_prior_candidates'])
        self.assertEqual(actual.attrs['kr_etf_risk_excluded_tickers'],{'122630.KS','777777.KS'})

    def test_etf_code_format_and_adequate_primary_avoids_extra_requests(self):
        self.assertEqual(batch.kr_etf_identity('0132D0','KoAct Kculture')[0],'0132D0.KS')
        self.assertIsNone(batch.kr_etf_identity('132D0','Bad'))
        self.assertIsNone(batch.kr_etf_identity('ABCDEFG','Bad'))
        self.assertEqual(batch.kr_etf_identity('69500','KODEX 200',numeric_padding=True)[0],'069500.KS')
        import sys, types
        from datetime import date
        stock=Mock()
        stock.get_market_ticker_list.side_effect=lambda day, market: ['005930'] if market=='KOSPI' else ['000123']
        stock.get_market_ticker_name.return_value='Stock'
        stock.get_etf_ticker_list.return_value=[str(i).zfill(6) for i in range(100,200)]
        stock.get_etf_ticker_name.return_value='ETF'
        with patch.dict(sys.modules, {'pykrx':types.SimpleNamespace(stock=stock)}):
            with patch('qp_current_gate_r60.latest_completed_session', return_value=date(2026,12,21)), patch.object(batch,'kr_etf_listings') as direct, patch.object(batch,'kr_etf_fdr_listings') as adapter:
                result=batch.kr_listings()
        direct.assert_not_called()
        adapter.assert_not_called()
        self.assertEqual(result.attrs['kr_etf_listing']['listed_unique'],100)
        self.assertFalse(result.attrs['kr_etf_listing']['whole_market_verified'])

    def test_explicit_date_window_and_adjusted_price_convention(self):
        feed=Mock()
        feed.history.return_value=pd.DataFrame()
        with patch.object(batch.yf,'Ticker',return_value=feed):
            self.assertIsNone(batch.scan_one('AAA',completed_at='2026-12-21T22:00:00Z'))
        args=feed.history.call_args.kwargs
        self.assertEqual(args['end'],'2026-12-22')
        self.assertEqual((pd.Timestamp(args['end'])-pd.Timestamp(args['start'])).days,190)
        self.assertNotIn('period',args)
        self.assertTrue(args['auto_adjust'])
        self.assertTrue(args['raise_errors'])

    def test_pacing_between_waves_no_sleep_after_rate_limit(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, patch.object(batch,'DATA',Path(tmp)):
            with patch.object(batch,'load_catalog',return_value=catalog()):
                with patch.object(batch,'scan_one',side_effect=[None,None,None,RuntimeError('HTTP 429'),None,None]) as scan:
                    with patch.object(batch.time,'sleep') as sleep:
                        info=batch.run(6)
        self.assertEqual(scan.call_count,6)
        self.assertTrue(info['rate_limited'])
        sleep.assert_called_once_with(batch.QUOTE_WAVE_PAUSE_SECONDS)

    def test_scan_entrypoint_writes_attempts_and_does_not_retry_same_run(self):
        import os, tempfile, json
        from pathlib import Path
        cat=catalog()
        calls=[]
        def scanner(ticker, **kwargs):
            calls.append(ticker)
            if ticker=='AAA':
                return None
            return {'asof_price':'2026-12-16','close':100.0,'score':50.0}
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(batch,'DATA',Path(tmp)), patch.object(batch,'load_catalog',return_value=cat) as loader:
                with patch.object(batch,'scan_one',side_effect=scanner), patch('qp_current_gate_r60.has_current_price',side_effect=lambda t, d, n: t!='000660.KS'):
                    with patch.dict(os.environ,{'GITHUB_RUN_ID':'fixture','GITHUB_RUN_ATTEMPT':'1'}):
                        first=batch.run(3)
                        second=batch.run(3)
                        third=batch.run(3)
            self.assertEqual((first['attempted'],second['attempted'],third['attempted']),(3,3,0))
            self.assertEqual(first['failure_categories'],{'history_unavailable':1,'stale_session':1})
            self.assertEqual(len(calls),len(set(calls)))
            self.assertEqual(set(calls),set(cat.ticker))
            state=json.loads((Path(tmp)/'state.json').read_text())
            self.assertEqual(set(state['attempts_by_ticker']),set(cat.ticker))
            self.assertNotIn('AAA',set(pd.read_csv(Path(tmp)/'scores.csv').ticker))
            self.assertEqual([x.kwargs['refresh'] for x in loader.call_args_list],[True,False,False])


    def test_rate_limit_stops_next_wave_and_persists_cooldown(self):
        import os, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, patch.object(batch,'DATA',Path(tmp)):
            with patch.object(batch,'load_catalog',return_value=catalog()) as load:
                with patch.object(batch,'scan_one',side_effect=RuntimeError('HTTP 429')) as scan:
                    with patch.dict(os.environ,{'GITHUB_RUN_ID':'rate-test','GITHUB_RUN_ATTEMPT':'1'}):
                        first=batch.run(6)
                        before=(Path(tmp)/'state.json').read_bytes()
                        second=batch.run(6)
            self.assertTrue(first['rate_limited'])
            self.assertEqual((first['attempted'],first['failed'],first['deferred']),(3,3,3))
            self.assertEqual(first['failure_categories'],{'rate_limit':3})
            self.assertTrue(second['cooldown_active'])
            self.assertEqual(second['attempted'],0)
            self.assertEqual(scan.call_count,3)
            self.assertEqual(load.call_count,1)
            self.assertEqual((Path(tmp)/'state.json').read_bytes(),before)

    def test_provider_error_not_hidden_as_missing_history(self):
        feed=Mock()
        feed.history.side_effect=RuntimeError('Could not resolve host query2.finance.yahoo.com')
        with patch.object(batch.yf,'Ticker',return_value=feed):
            with self.assertRaisesRegex(RuntimeError,'resolve host'):
                batch.scan_one('AAA')
        self.assertTrue(feed.history.call_args.kwargs['raise_errors'])
        self.assertEqual(batch.failure_category('RuntimeError: Could not resolve host'),'provider_error')
        self.assertEqual(batch.failure_category('YFPricesMissingError: no price data'),'history_unavailable')


class FailureTests(unittest.TestCase):
    def test_categories(self):
        for reason, expected in [('YFRateLimitError','rate_limit'),('HTTP 429','rate_limit'),('latest completed session missing','stale_session'),('insufficient price history','history_unavailable'),('TimeoutError','provider_error'),('HTTP 403','provider_error'),('ValueError','unknown_error')]:
            with self.subTest(reason=reason): self.assertEqual(batch.failure_category(reason),expected)


if __name__=='__main__':
    unittest.main()

