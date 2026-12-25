"""Research-only investor-flow ranking. Inputs must be verified daily KRW observations."""
import math

def discover(rows, sessions, period=5):
    if period not in (1,3,5,10,20):
        raise ValueError("unsupported period")
    dates=list(sessions)
    if len(dates)<2*period or dates!=sorted(set(dates)):
        raise ValueError("verified ordered trading sessions required")
    dates=dates[-2*period:]
    groups={}
    for r in rows:
        if r.get("market")!="KR" or r.get("verified") is not True or r.get("final") is not True or r.get("date") not in dates:
            continue
        if not r.get("symbol"): continue
        groups.setdefault(r["symbol"],{}).setdefault(r["date"],[]).append(r)
    out=[]
    for symbol, by_date in groups.items():
        if any(len(by_date.get(d,[]))!=1 for d in dates): continue
        records=[by_date[d][0] for d in dates]
        if any(r.get("asset_type","STOCK")!="STOCK" or r.get("unit","KRW")!="KRW"
               or any(type(r.get(k)) is not int for k in ("foreign_net_krw","institution_net_krw","turnover_krw"))
               for r in records): continue
        try:
            f,i,t=zip(*[(float(r["foreign_net_krw"]),float(r["institution_net_krw"]),float(r["turnover_krw"])) for r in records])
        except (KeyError,ValueError,TypeError,OverflowError): continue
        if any(not math.isfinite(v) for v in (*f,*i,*t)) or any(v<=0 for v in t): continue
        if any(abs(a)>c or abs(b)>c or abs(a+b)>c for a,b,c in zip(f,i,t)): continue
        prev=sum(f[:period]); net=sum(f[period:]); inst=sum(i[period:])
        turnover=sum(t[period:]); old_turnover=sum(t[:period])
        strength=net/turnover
        acceleration=strength-prev/old_turnover
        persistence=sum(v>0 for v in f[period:])/period
        labels=[]
        if prev<=0<net: labels.append("매수 전환")
        if net>0 and acceleration>0: labels.append("매수 가속")
        if net>0 and persistence>=.8: labels.append("지속 순매수")
        if net>0 and inst>0: labels.append("동반 매수")
        out.append(dict(symbol=symbol,as_of=dates[-1],period=period,foreign_net_krw=net,institution_net_krw=inst,institution_strength=inst/turnover,foreign_change_krw=net-prev,foreign_strength=strength,acceleration=acceleration,persistence=persistence,turnover_growth=turnover/old_turnover-1,combined_strength=(net+inst)/turnover,labels=labels))
    return sorted(out,key=lambda r:(-r["acceleration"],-r["foreign_strength"],r["symbol"]))
