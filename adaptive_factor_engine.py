"""Guarded adaptive factor composition. Experimental; no order execution."""
import math

BASE = {"up":(.60,.30,.10),"down":(.25,.35,.40),"range":(.35,.45,.20),"volatile":(.25,.35,.40)}
OPTIONAL = ("flow","global_issue","theme","company","ml")
def valid(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and 0<=x<=100

def evaluate(regime, period, core, factors, session):
    if regime not in BASE or period not in ("short","swing","medium") or not session:
        return {"status":"blocked","reason":"missing_context"}
    keys=("technical","entry","safety")
    if not all(valid(core.get(k)) for k in keys):
        return {"status":"blocked","reason":"invalid_core"}
    shift={"short":.05,"swing":0,"medium":-.05}[period]
    a,b,c=BASE[regime]
    weights=dict(zip(keys,(a-shift,b+shift,c)))
    values={k:core[k] for k in keys}
    missing=[]
    for k in OPTIONAL:
        f=factors.get(k,{})
        if isinstance(f,dict) and f.get("verified") is True and f.get("session")==session and valid(f.get("score")):
            weights[k]=.05
            values[k]=f["score"]
        else:
            missing.append(k)
    # Preserve core risk weight; optional signals draw from technical and entry.
    extra=.05*(len(OPTIONAL)-len(missing))
    for k in ("technical","entry"):
        weights[k]*=(1-c-extra)/(1-c)
    return {"status":"experimental","score":round(sum(weights[k]*values[k] for k in weights),4),"weights":weights,"missing":missing,"session":session}
