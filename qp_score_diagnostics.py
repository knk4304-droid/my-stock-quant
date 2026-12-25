"""Describe the existing technical score and research-only continuous challenger."""
import pandas as pd
import numpy as np

def describe(frame):
    if 'score' not in frame: return None
    score=pd.to_numeric(frame['score'],errors='coerce')
    d=frame.loc[np.isfinite(score)&score.between(0,100)].copy()
    s=score.loc[d.index]
    if d.empty: return None
    hist=s.value_counts()
    result={'count':len(s),'unique':s.nunique(),'min':float(s.min()),'max':float(s.max()),'mode':float(hist.index[0]),'mode_count':int(hist.iloc[0])}
    if 'continuous_score_challenger' in d:
        c=pd.to_numeric(d['continuous_score_challenger'],errors='coerce')
        pair=np.isfinite(c)&c.between(0,100)
        if pair.any():
            result['paired']={'count':int(pair.sum()),'baseline_unique':int(s[pair].nunique()),'challenger_unique':int(c[pair].nunique()),'challenger_min':float(c[pair].min()),'challenger_max':float(c[pair].max())}
    return result
