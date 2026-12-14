import unittest
from market_batch_v90 import failure_category
class FailureTests(unittest.TestCase):
    def test_categories(self):
        for reason, expected in [('YFRateLimitError','rate_limit'),('HTTP 429','rate_limit'),('latest completed session missing','stale_session'),('insufficient price history','history_unavailable'),('TimeoutError','provider_error'),('HTTP 403','provider_error'),('ValueError','unknown_error')]:
            with self.subTest(reason=reason): self.assertEqual(failure_category(reason),expected)
