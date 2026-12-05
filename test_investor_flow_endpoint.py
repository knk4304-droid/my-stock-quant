import pytest
from investor_flow_endpoint import fetch_daily,PATH,TR_ID

def test_daily_endpoint():
    row=dict(stck_bsop_date="20261204",frgn_ntby_tr_pbmn="2",orgn_ntby_tr_pbmn="1",acml_tr_pbmn="100")
    def get(path,tr,params):
        assert path==PATH and tr==TR_ID
        assert params["FID_INPUT_DATE_1"]=="20261204"
        return {"rt_cd":"0","output1":{"stck_prpr":"100"},"output2":[row]}
    assert fetch_daily(get,"005930","2026-12-04")==[row]

def test_reject_error():
    with pytest.raises(ValueError):
        fetch_daily(lambda *a:{"rt_cd":"1"},"005930","2026-12-04")
