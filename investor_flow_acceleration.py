"""Research-only rolling investor-flow differences, in percentage points."""
import math
from datetime import date

def acceleration(rows, sessions, expected_session, baseline=5):
    if baseline not in (3,5,10,20):
        raise ValueError("unsupported baseline")
    dates=list(sessions)
    if len(dates)<baseline+5 or dates!=sorted(set(dates)) or dates[-1]!=expected_session:
        return []
    try:
        for d in dates: date.fromisoformat(d)
    except (ValueError,TypeError): return []
    dates=dates[-(baseline+5):]
    groups={}
    for r in rows:
        if r.get("market")=="KR" and r.get("verified") is True and r.get("final") is True and r.get("date") in dates and r.get("symbol"):
            groups.setdefault(r["symbol"],{}).setdefault(r["date"],[]).append(r)
    result=[]
    for symbol, days in groups.items():
        if any(len(days.get(d,[]))!=1 for d in dates): continue
        try:
            pairs=[(float(days[d][0]["foreign_net_krw"]),float(days[d][0]["turnover_krw"])) for d in dates]
        except (KeyError,ValueError,TypeError,OverflowError): continue
        if any(not math.isfinite(f) or not math.isfinite(t) or t<=0 or abs(f)>t for f,t in pairs): continue
        ratios=[100*f/t for f,t in pairs]
        g=[ratios[j]-sum(ratios[j-baseline:j])/baseline for j in range(baseline,len(ratios))]
        v=[b-a for a,b in zip(g,g[1:])]
        a=[y-x for x,y in zip(v,v[1:])]
        result.append({"symbol":symbol,"as_of":dates[-1],"baseline":baseline,"ratio_pct":ratios[-1],"improvement_pp":g[-1],"velocity_pp":v[-1],"acceleration_pp":a[-1],"mean_velocity_pp":sum(v)/len(v),"mean_acceleration_pp":sum(a)/len(a),"positive_velocity_days":sum(x>0 for x in v),"history_pp":g,"research_only":True})
    return sorted(result,key=lambda r:(-r["mean_acceleration_pp"],-r["mean_velocity_pp"],r["symbol"]))
