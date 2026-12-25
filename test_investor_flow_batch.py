import unittest
from unittest.mock import Mock
from datetime import date,timedelta
from urllib.error import HTTPError
from investor_flow_batch import collect_batch

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.sessions=[(date(2026,11,1)+timedelta(days=i)).isoformat() for i in range(40) if (date(2026,11,1)+timedelta(days=i)).weekday()<5]
        self.client=Mock()
        self.rows=[dict(stck_bsop_date=d.replace("-",""),frgn_ntby_tr_pbmn="2",orgn_ntby_tr_pbmn="-1",acml_tr_pbmn="100") for d in self.sessions]
    def run_batch(self):
        return collect_batch(["005930","000660"],self.sessions,net_unit_krw=1000,turnover_unit_krw=1000,client=self.client,required_sessions=len(self.sessions))
    def test_success(self):
        self.client.get.return_value={"rt_cd":"0","output2":self.rows}
        result=self.run_batch()
        self.assertEqual(result["coverage"],1)
        self.assertEqual(len(result["rows"]),2*len(self.sessions))
        self.assertEqual(result["rows"][0]["foreign_net_krw"],2000)
    def test_auth_failure(self):
        self.client._authenticate.side_effect=RuntimeError("auth")
        with self.assertRaises(RuntimeError):self.run_batch()
        self.client.get.assert_not_called()
    def test_provider_block(self):
        self.client.get.side_effect=HTTPError("https://example.invalid",429,"limit",None,None)
        result=self.run_batch()
        self.assertEqual(result["coverage"],0)
        self.assertEqual(self.client.get.call_count,1)
        self.assertEqual(result["failures"]["000660"],"not_attempted_provider_block")
    def test_duplicate_calendar(self):
        with self.assertRaises(ValueError):
            collect_batch(["005930"],self.sessions+[self.sessions[-1]],net_unit_krw=1000,turnover_unit_krw=1000,client=self.client)
        self.client.get.assert_not_called()
    def test_missing_sessions(self):
        self.client.get.return_value={"rt_cd":"0","output2":self.rows[:-1]}
        self.assertEqual(self.run_batch()["coverage"],0)
    def test_backfill(self):
        def get(path,tr_id,params):
            day=params["FID_INPUT_DATE_1"]
            return {"rt_cd":"0","output2":[r for r in self.rows if r["stck_bsop_date"]<=day][-20:]}
        self.client.get.side_effect=get
        result=self.run_batch()
        self.assertEqual(result["coverage"],1)
        self.assertEqual(len(result["rows"]),2*len(self.sessions))
        self.assertEqual(self.client.get.call_count,4)
if __name__=="__main__":unittest.main()
