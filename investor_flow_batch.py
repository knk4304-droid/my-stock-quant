"""Private batch collector; no publication. Explicit verified units and calendar required."""
from investor_flow_transport import KISReadOnly
from investor_flow_endpoint import fetch_daily
from investor_flow_kis import normalize
from datetime import date
import re
from urllib.error import HTTPError

def collect_batch(symbols, completed_sessions, *, net_unit_krw, turnover_unit_krw, client=None, required_sessions=20):
    sessions=list(completed_sessions)
    if sessions!=sorted(set(sessions)):
        raise ValueError("ordered unique session calendar required")
    if not 20<=required_sessions<=40 or len(sessions)<required_sessions or any(date.fromisoformat(d).isoformat()!=d for d in sessions):
        raise ValueError("verified session calendar required")
    if net_unit_krw not in (1,1000,1000000) or turnover_unit_krw not in (1,1000,1000000):
        raise ValueError("documented units required")
    symbols=list(dict.fromkeys(symbols))
    if not symbols or len(symbols)>100 or any(not re.fullmatch(r"[0-9]{6}",s) for s in symbols):
        raise ValueError("invalid batch")
    client=client or KISReadOnly()
    client._authenticate()  # Fail once before entering the symbol loop.
    rows=[]; failures={}
    for symbol in symbols:
        try:
            raw=fetch_daily(client.get,symbol,sessions[-1])
            normalized=normalize(symbol,raw,sessions,net_unit_krw=net_unit_krw,turnover_unit_krw=turnover_unit_krw)
            # Backfill missing comparison sessions using the same documented date parameter.
            required=set(sessions[-required_sessions:])
            for _ in range(3):
                missing=required-{r["date"] for r in normalized}
                if not missing: break
                older=normalize(symbol,fetch_daily(client.get,symbol,max(missing)),sessions,net_unit_krw=net_unit_krw,turnover_unit_krw=turnover_unit_krw)
                if len({r["date"] for r in older})!=len(older): raise ValueError("duplicate backfill history")
                known={r["date"]:r for r in normalized}
                for r in older:
                    if r["date"] in known and known[r["date"]]!=r: raise ValueError("conflicting backfill history")
                new=[r for r in older if r["date"] not in known]
                if not new: break
                normalized.extend(new)
            days=[r["date"] for r in normalized]
            if len(days)!=len(set(days)) or not required.issubset(days):
                raise ValueError("incomplete or duplicate history")
            rows.extend(normalized)
        except HTTPError as exc:
            failures[symbol]=type(exc).__name__
            if exc.code in (401,403,429):
                for pending in symbols[symbols.index(symbol)+1:]:
                    failures[pending]="not_attempted_provider_block"
                break
        except Exception as exc:
            failures[symbol]=type(exc).__name__
    return {"rows":rows,"failures":failures,"coverage":(len(symbols)-len(failures))/len(symbols),"asof":sessions[-1]}
