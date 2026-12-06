import unittest
from investor_flow_endpoint import fetch_daily, PATH, TR_ID


class FlowEndpointTest(unittest.TestCase):
    def test_daily_endpoint(self):
        row = dict(stck_bsop_date="20261204", frgn_ntby_tr_pbmn="2",
                   orgn_ntby_tr_pbmn="1", acml_tr_pbmn="100")

        def get(path, tr, params):
            self.assertEqual(path, PATH)
            self.assertEqual(tr, TR_ID)
            self.assertEqual(params["FID_INPUT_DATE_1"], "20261204")
            return {"rt_cd": "0", "output1": {"stck_prpr": "100"}, "output2": [row]}

        self.assertEqual(fetch_daily(get, "005930", "2026-12-04"), [row])

    def test_reject_error(self):
        with self.assertRaises(ValueError):
            fetch_daily(lambda *a: {"rt_cd": "1"}, "005930", "2026-12-04")
