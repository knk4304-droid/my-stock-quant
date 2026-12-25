"""Read-only KIS flow adapter. Explicit units and completed sessions required."""
from decimal import Decimal, InvalidOperation
from datetime import datetime
import re

def normalize(symbol, records, completed_sessions, *, net_unit_krw, turnover_unit_krw):
    if not re.fullmatch(r"[0-9]{6}",symbol):
        raise ValueError("KR six-digit symbol required")
    if net_unit_krw not in (1,1000,1000000) or turnover_unit_krw not in (1,1000,1000000):
        raise ValueError("documented currency units required")
    allowed=set(completed_sessions)
    rows=[]
    for r in records:
        try:
            day=datetime.strptime(r["stck_bsop_date"],"%Y%m%d").date().isoformat()
            if day not in allowed: continue
            f=Decimal(r["frgn_ntby_tr_pbmn"])*net_unit_krw
            i=Decimal(r["orgn_ntby_tr_pbmn"])*net_unit_krw
            t=Decimal(r["acml_tr_pbmn"])*turnover_unit_krw
            if not all(v.is_finite() for v in (f,i,t)) or t<=0 or abs(f)>t or abs(i)>t: continue
        except (KeyError,TypeError,ValueError,InvalidOperation): continue
        rows.append(dict(symbol=symbol,market="KR",date=day,foreign_net_krw=int(f),institution_net_krw=int(i),turnover_krw=int(t),verified=True,final=True,source="KIS"))
    return rows

def collect(symbols, fetch_daily, completed_sessions, *, net_unit_krw, turnover_unit_krw):
    """Injected authenticated daily read-only fetch; no token or order handling."""
    rows=[]; failures={}
    for symbol in dict.fromkeys(symbols):
        try:
            payload=fetch_daily(symbol)
            if not isinstance(payload,list): raise ValueError("invalid response")
            result=normalize(symbol,payload,completed_sessions,net_unit_krw=net_unit_krw,turnover_unit_krw=turnover_unit_krw)
            if not result: raise ValueError("no verified rows")
            rows.extend(result)
        except Exception as exc:
            failures[symbol]=type(exc).__name__
    return rows,failures
