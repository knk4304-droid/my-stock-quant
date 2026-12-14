"""Read-only KIS daily investor endpoint; caller supplies authenticated GET."""
from datetime import date
import re

PATH="/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily"
TR_ID="FHPTJ04160001"
FIELDS={"stck_bsop_date","frgn_ntby_tr_pbmn","orgn_ntby_tr_pbmn","acml_tr_pbmn"}

def fetch_daily(get, symbol, session):
    if not re.fullmatch(r"[0-9]{6}",symbol): raise ValueError("invalid symbol")
    day=date.fromisoformat(session).strftime("%Y%m%d")
    params={"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":symbol,"FID_INPUT_DATE_1":day,"FID_ORG_ADJ_PRC":"","FID_ETC_CLS_CODE":""}
    payload=get(PATH,TR_ID,params)
    if not isinstance(payload,dict) or str(payload.get("rt_cd"))!="0":
        raise ValueError("KIS request failed")
    rows=[]
    for key in ("output1","output2"):
        part=payload.get(key,[])
        if isinstance(part,dict): part=[part]
        if isinstance(part,list):
            rows.extend(r for r in part if isinstance(r,dict) and FIELDS.issubset(r))
    if not rows: raise ValueError("daily flow fields missing")
    return rows
