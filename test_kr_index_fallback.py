import unittest
from qp_index_live import quote_with_fallback

def fail(**kwargs):
    raise RuntimeError('provider unavailable')

class FallbackTests(unittest.TestCase):
    def test_current_kr_quote(self):
        for ticker in ('^KS11','^KQ11'):
            q=quote_with_fallback(ticker,fail,lambda code:dict(itemCode=code,stockExchangeType={'code':{'KOSPI':'KS','KOSDAQ':'KQ'}[code],'zoneId':'Asia/Seoul'},localTradedAt='2026-12-14T14:59:00+09:00',closePrice='3,000.00',fluctuationsRatio='1.2'),now='2026-12-14T15:05:00+09:00')
            self.assertEqual(q[0],3000)
            self.assertIn('네이버',q[3])
    def test_invalid_quotes(self):
        for stamp,price in [('2026-12-14T14:00:00+09:00','3000'),('2026-12-14T15:06:00+09:00','3000'),('2026-12-14T15:00:00+09:00','nan')]:
            with self.assertRaises(ValueError):
                quote_with_fallback('^KS11',fail,lambda code:dict(itemCode=code,stockExchangeType={'code':{'KOSPI':'KS','KOSDAQ':'KQ'}[code],'zoneId':'Asia/Seoul'},localTradedAt=stamp,closePrice=price,fluctuationsRatio='1'),now='2026-12-14T15:05:00+09:00')
    def test_us_unchanged(self):
        with self.assertRaises(RuntimeError):
            quote_with_fallback('^GSPC',fail,lambda code:self.fail('unexpected fallback'),now='2026-12-14T15:05:00+09:00')
