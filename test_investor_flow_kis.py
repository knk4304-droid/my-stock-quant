from investor_flow_kis import normalize, collect

def test_units_and_completed_sessions():
    row=dict(stck_bsop_date="20261204",frgn_ntby_tr_pbmn="2",orgn_ntby_tr_pbmn="-1",acml_tr_pbmn="10000000")
    result=normalize("005930",[row],["2026-12-04"],net_unit_krw=1000000,turnover_unit_krw=1)
    assert result[0]["foreign_net_krw"]==2000000
    assert not normalize("005930",[row],["2026-12-03"],net_unit_krw=1000000,turnover_unit_krw=1)
    assert not normalize("005930",[{**row,"acml_tr_pbmn":"1"}],["2026-12-04"],net_unit_krw=1000000,turnover_unit_krw=1)

def test_failure_is_not_zero():
    rows, failures=collect(["005930"],lambda s: None,["2026-12-04"],net_unit_krw=1,turnover_unit_krw=1)
    assert rows==[] and "005930" in failures
