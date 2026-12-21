import unittest

import pandas as pd

from qp_us_listing_identity import directory_identity, explicit_special_security, quote_symbol
from qp_universe_r18 import eligible


class USIdentityTests(unittest.TestCase):
    def test_explicit_specials_and_ambiguous_symbols(self):
        for name in ("Example Corp - Warrants", "Example Corp - Rights",
                     "Example Corp - Units", "Example Corp - Series A Preferred Stock"):
            self.assertTrue(explicit_special_security(name))
            self.assertIsNone(directory_identity("EXM", name, "N", "N")[0])
        self.assertIsNone(quote_symbol("EXM$A", "Example Corp - Common Stock"))
        self.assertIsNone(quote_symbol("EXM/A", "Example Corp - Common Stock"))
        self.assertEqual(quote_symbol("BRK.B", "Berkshire Hathaway Inc. - Class B Common Stock"), "BRK-B")

    def test_explicit_flags_and_legacy_rows(self):
        self.assertEqual(directory_identity("ABC", "ABC Exchange Traded Fund", "Y", "N")[0], ("ABC", "ETF"))
        self.assertIsNone(directory_identity("ABC", "ABC Corp", "", "N")[0])
        self.assertIsNone(directory_identity("ABC", "ABC Corp", "N", "Y")[0])
        df = pd.DataFrame([
            ("ABC", "ABC Corp - Common Stock", "NASDAQ", "STOCK"),
            ("XYZ", "XYZ Corp - Warrants", "NASDAQ", "STOCK"),
            ("DEF-A", "DEF Corp - Common Stock", "NYSE/OTHER", "STOCK"),
            ("BRK-B", "Berkshire Hathaway - Class B Common Stock", "NYSE/OTHER", "STOCK"),
            ("005930.KS", "삼성전자", "KOSPI", "STOCK"),
        ], columns=["ticker", "name", "market", "asset_type"])
        self.assertEqual(eligible(df).ticker.tolist(), ["ABC", "BRK-B", "005930.KS"])


if __name__ == "__main__":
    unittest.main()
