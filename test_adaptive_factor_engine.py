import unittest
from adaptive_factor_engine import evaluate
class AdaptiveTests(unittest.TestCase):
    def test_weights_and_missing(self):
        r=evaluate("down","short",dict(technical=80,entry=70,safety=60),{"flow":{"verified":True,"session":"2026-12-11","score":90},"theme":{"verified":True,"session":"old","score":100}},"2026-12-11")
        self.assertAlmostEqual(sum(r["weights"].values()),1)
        self.assertEqual(r["weights"]["safety"],.4)
        self.assertIn("theme",r["missing"])
        self.assertIn("flow",r["weights"])
    def test_invalid(self):
        self.assertEqual(evaluate("up","short",dict(technical=101,entry=70,safety=60),{},"2026-12-11")["status"],"blocked")
if __name__=="__main__": unittest.main()
