import unittest
import numpy as np
import pandas as pd
from qp_patterns import features
class RSIBoundaries(unittest.TestCase):
    def test_rsi(self):
        for c, expected in [(np.arange(100.,165.),100),(np.full(65,100.),50),(np.arange(165.,100.,-1),0)]:
            with self.subTest(expected=expected):
                result=features(pd.DataFrame({'Close':c,'High':c+1,'Low':c-1,'Volume':1000}))
                self.assertEqual(result['entry_rsi'],expected)
                if expected==100: self.assertEqual(result['entry_judgment'],'매수보류')
