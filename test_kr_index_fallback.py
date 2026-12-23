import unittest
from qp_index_live import quote_with_fallback

def fail(**kwargs):
    raise RuntimeError('provider unavailable')

class FallbackTests(unittest.TestCase):
    def test_current_kr_quote(self):
        for ticker in ('^KS11','^KQ11'):
            q=quote_with_fallback(ticker,fail,lambda code:dict(itemCode=code,stockExchangeType={'code':{'KOSPI':'KS','KOSDAQ':'KQ'}[code],'zoneId':'Asia/Seoul'},localTradedAt='2026-12-14T14:59:00+09:00',closePrice='3,000.00',fluctuationsRatio='1.2',marketStatus='OPEN'),now='2026-12-14T15:05:00+09:00')
            self.assertEqual(q[0],3000)
            self.assertIn('네이버',q[3])
    def test_invalid_quotes(self):
        for stamp,price in [('2026-12-14T14:00:00+09:00','3000'),('2026-12-14T15:06:00+09:00','3000'),('2026-12-14T15:00:00+09:00','nan')]:
            with self.assertRaises(ValueError):
                quote_with_fallback('^KS11',fail,lambda code:dict(itemCode=code,stockExchangeType={'code':{'KOSPI':'KS','KOSDAQ':'KQ'}[code],'zoneId':'Asia/Seoul'},localTradedAt=stamp,closePrice=price,fluctuationsRatio='1',marketStatus='OPEN'),now='2026-12-14T15:05:00+09:00')
    def test_us_unchanged(self):
        with self.assertRaises(RuntimeError):
            quote_with_fallback('^GSPC',fail,lambda code:self.fail('unexpected fallback'),now='2026-12-14T15:05:00+09:00')

    def test_completed_session_and_holiday(self):
        def quote(code, stamp='2026-12-11T15:30:00+09:00', status='CLOSE'):
            return dict(itemCode=code, stockExchangeType={'code':'KS','zoneId':'Asia/Seoul'}, localTradedAt=stamp, closePrice='3000', fluctuationsRatio='1', marketStatus=status)
        for now in ('2026-12-13T12:00:00+09:00','2026-12-14T08:00:00+09:00'):
            self.assertIn('확정 종가', quote_with_fallback('^KS11',fail,quote,now=now)[3])
        for stamp,status in [('2026-12-10T15:30:00+09:00','CLOSE'),('2026-12-11T15:29:00+09:00','CLOSE'),('2026-12-11T15:30:00+09:00','OPEN')]:
            with self.assertRaises(ValueError):
                quote_with_fallback('^KS11',fail,lambda code:quote(code,stamp,status),now='2026-12-13T12:00:00+09:00')


    def test_fresh_stamp_with_non_open_or_missing_market_status_is_rejected(self):
        for status in ('PREOPEN', 'CLOSE', 'UNKNOWN', None):
            with self.subTest(status=status):
                def quote(code):
                    row = dict(itemCode=code, stockExchangeType={'code': 'KS', 'zoneId': 'Asia/Seoul'},
                               localTradedAt='2026-12-14T15:00:00+09:00',
                               closePrice='3000', fluctuationsRatio='1')
                    if status is not None:
                        row['marketStatus'] = status
                    return row
                with self.assertRaises(ValueError):
                    quote_with_fallback('^KS11', fail, quote, now='2026-12-14T15:05:00+09:00')
