"""Explicit freshness and coverage gate for research flow rankings."""
from investor_flow_discovery import discover

SORT_KEYS = {"foreign":"foreign_net_krw","increase":"foreign_change_krw","institution":"institution_net_krw","combined":"combined_strength","strength":"foreign_strength","turnover":"turnover_growth","acceleration":"acceleration"}

def rank(rows, sessions, expected_session, universe, period=5, option="acceleration", limit=10):
    if option not in SORT_KEYS or not 1<=limit<=100:
        raise ValueError("invalid ranking option")
    universe=set(universe)
    if period not in (1,3,5,10,20):
        raise ValueError("unsupported period")
    if len(sessions)<2*period or list(sessions)!=sorted(set(sessions)) or sessions[-1]!=expected_session or not universe:
        return {"status":"BLOCKED","reason":"missing_or_stale_sessions","rows":[]}
    candidates=discover([r for r in rows if r.get("symbol") in universe],sessions,period)
    coverage=len(candidates)/len(universe)
    if coverage<.8:
        return {"status":"BLOCKED","reason":"insufficient_coverage","coverage":coverage,"rows":[]}
    key=SORT_KEYS[option]
    if option=="institution":
        candidates=[r for r in candidates if r["institution_net_krw"]>0]
    if option=="combined":
        candidates=[r for r in candidates if r["foreign_net_krw"]>0 and r["institution_net_krw"]>0]
    if option=="institution": key="institution_strength"
    candidates.sort(key=lambda r:(-r[key],r["symbol"]))
    return {"status":"RESEARCH_ONLY","as_of":expected_session,"coverage":coverage,"rows":candidates[:limit]}
