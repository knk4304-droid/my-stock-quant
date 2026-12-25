"""Read-only flow collection and ranking; no orders, publication or implicit units."""
from investor_flow_batch import collect_batch
from investor_flow_transport import KISReadOnly
from investor_flow_options import rank, OPTIONS, INSTITUTION_OPTIONS

def collect_and_rank(symbols, sessions, expected_session, *, option, net_unit_krw, turnover_unit_krw, period=5, client=None):
    symbols=list(dict.fromkeys(symbols))
    if option not in (*OPTIONS,*INSTITUTION_OPTIONS) or period not in (1,3,5,10,20):
        raise ValueError("invalid ranking configuration")
    if not symbols or len(sessions)<max(20,2*period) or list(sessions)!=sorted(set(sessions)) or sessions[-1]!=expected_session:
        raise ValueError("invalid universe or calendar")
    required=set(sessions[-max(20,2*period):])
    client=client or KISReadOnly()
    rows=[]; failures={}
    for offset in range(0,len(symbols),100):
        group=symbols[offset:offset+100]
        batch=collect_batch(group,sessions,net_unit_krw=net_unit_krw,turnover_unit_krw=turnover_unit_krw,client=client,required_sessions=max(20,2*period))
        rows.extend(batch["rows"])
        failures.update(batch["failures"])
        if any(v in ("HTTPError","not_attempted_provider_block") for v in batch["failures"].values()):
            failures.update({s:"not_attempted_provider_block" for s in symbols[offset+100:]})
            break
    histories={s:[] for s in symbols}
    for r in rows:
        if r["symbol"] in histories and r.get("verified") is True and r.get("final") is True:
            histories[r["symbol"]].append(r["date"])
    current={s for s,days in histories.items() if required.issubset(days) and len(days)==len(set(days))}
    for symbol in symbols:
        if symbol not in current:
            failures.setdefault(symbol,"incomplete_or_duplicate_history")
    rows=[r for r in rows if r["symbol"] in current and r["symbol"] in symbols and r["symbol"] not in failures and r.get("verified") is True and r.get("final") is True and r["date"] in sessions]
    coverage=sum(s not in failures for s in symbols)/len(symbols)
    result=rank(rows,sessions,expected_session,symbols,option,period=period) if coverage>=.8 else {"status":"BLOCKED","rows":[],"reason":"coverage"}
    return {**result,"collection_coverage":coverage,"failures":failures,"asof":expected_session}
