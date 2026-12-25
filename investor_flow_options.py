"""Research-only six-option flow ranking; preserves existing application options."""
from investor_flow_discovery import discover
from investor_flow_acceleration import acceleration

OPTIONS=("외국인 수급 강도순","외국인 수급 증가순","외국인 수급 가속도순","종합 수급 유망순")

INSTITUTION_OPTIONS=("기관 순매수순","외국인·기관 동반 매수")

def append_options(existing):
    return tuple(dict.fromkeys((*existing,*OPTIONS,*INSTITUTION_OPTIONS)))

def percentile(rows,key):
    n=len(rows)
    from bisect import bisect_left, bisect_right
    values=sorted(r[key] for r in rows)
    return {r['symbol']:50*(bisect_left(values,r[key])+bisect_right(values,r[key]))/n for r in rows} if n else {}

def rank(rows,sessions,expected_session,universe,option,period=5,limit=20):
    if option in INSTITUTION_OPTIONS:
        from investor_flow_rank import rank as rank_flow
        result=rank_flow(rows,sessions,expected_session,universe,period=period,option="institution" if option==INSTITUTION_OPTIONS[0] else "combined",limit=limit)
        result["rows"]=[r for r in result["rows"] if r["institution_net_krw"]>0][:limit]
        if not 1<=limit<=100: raise ValueError("invalid limit")
        return result
    if option not in OPTIONS or not 1<=limit<=100: raise ValueError("invalid option")
    universe=set(universe)
    if period not in (1,3,5,10,20): raise ValueError('unsupported period')
    if len(sessions)<max(10,2*period) or list(sessions)!=sorted(set(sessions)) or sessions[-1]!=expected_session or not universe:
        return {"status":"BLOCKED","rows":[],"reason":"stale_or_missing"}
    rows=[r for r in rows if r.get("symbol") in universe]
    base=discover(rows,sessions,period)
    acc={r["symbol"]:r for r in acceleration(rows,sessions,expected_session,baseline=5)}
    data=[{**r,**acc[r["symbol"]]} for r in base if r["symbol"] in acc]
    coverage=len(data)/len(universe)
    if coverage<.8: return {"status":"BLOCKED","rows":[],"coverage":coverage,"reason":"coverage"}
    keys=("foreign_net_krw","foreign_strength","persistence","foreign_change_krw","improvement_pp","mean_velocity_pp","mean_acceleration_pp","positive_velocity_days","combined_strength","turnover_growth")
    p={k:percentile(data,k) for k in keys}
    for r in data:
        s=r["symbol"]
        q=lambda k:p[k][s]
        r["strength_score"]=.2*q("foreign_net_krw")+.6*q("foreign_strength")+.2*q("persistence")
        r["growth_score"]=.25*q("foreign_change_krw")+.75*q("improvement_pp")
        r["acceleration_score"]=.4*q("mean_velocity_pp")+.4*q("mean_acceleration_pp")+.2*q("positive_velocity_days")
        r["flow_score"]=.25*r["strength_score"]+.25*r["growth_score"]+.3*r["acceleration_score"]+.15*q("combined_strength")+.05*q("turnover_growth")
    key=("strength_score","growth_score","acceleration_score","flow_score")[OPTIONS.index(option)]
    data=[r for r in data if r["foreign_net_krw"]>0 and r["ratio_pct"]>0]
    if option==OPTIONS[1]: data=[r for r in data if r['foreign_change_krw']>0 and r['improvement_pp']>0]
    if option==OPTIONS[2]: data=[r for r in data if r["mean_velocity_pp"]>0 and r["mean_acceleration_pp"]>0]
    return {"status":"RESEARCH_ONLY","coverage":coverage,"as_of":expected_session,"rows":sorted(data,key=lambda r:(-r[key],r["symbol"]))[:limit],"limitations":"Flow only; technical and risk validation pending"}
