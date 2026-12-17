"""Offline challenger diagnostics; no production ranking or order changes."""
import numpy as np
import pandas as pd

def diagnose(frame):
    cols=['score','return_5d_pct','return_20d_pct','volatility_annual','ranking_score']
    out={}
    for k in cols:
        if k not in frame: continue
        x=pd.to_numeric(frame[k],errors='coerce')
        x=x[np.isfinite(x)]
        out[k]={'count':len(x),'unique':int(x.nunique()),'std':float(x.std(ddof=0)) if len(x) else None,'tie_fraction':float(1-x.nunique()/len(x)) if len(x) else None}
    return out

def challenger(frame,period):
    """Relative ranks within market and asset type; small groups stay unscored."""
    d=frame.copy()
    fields=['score','return_5d_pct','return_20d_pct','volatility_annual']
    for k in fields: d[k]=pd.to_numeric(d[k],errors='coerce')
    d=d.loc[np.isfinite(d[fields]).all(axis=1)&d.score.between(0,100)&d.volatility_annual.ge(0)].copy()
    d['candidate_score']=np.nan
    d['validation_status']='UNVALIDATED'
    for _,g in d.groupby(['market','asset_type'],dropna=True):
        if len(g)<10: continue
        pct=lambda x: 100*(x.rank(method='average')-.5)/len(x)
        accel=g.return_5d_pct-g.return_20d_pct/4
        heat=(g.return_5d_pct-8).clip(lower=0)+(-g.return_5d_pct-7).clip(lower=0)
        w=.35 if period.startswith('단기') else .25 if period.startswith('스윙') else .10
        d.loc[g.index,'candidate_score']=(.35*pct(g.score)+w*pct(accel)+(.45-w)*pct(g.return_20d_pct)+.15*pct(-g.volatility_annual)+.05*pct(-heat))
    return d
