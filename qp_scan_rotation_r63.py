"""Fair, oldest-first rotation; no historical score or preferred ticker influences priority."""
import pandas as pd

def record_attempts(state, catalog, tickers, now, *, run_id=None):
    """Keep actual attempts (including failures) distinct from successful scan timestamps."""
    allowed=set(catalog.ticker.astype(str))
    prior=state.get('attempts_by_ticker',{})
    prior=prior if isinstance(prior,dict) else {}
    attempts={t:v for t,v in prior.items() if t in allowed}
    attempted={str(t) for t in tickers if str(t) in allowed}
    attempts.update({t:pd.to_datetime(now,utc=True).isoformat() for t in attempted})
    seen=set(state.get('scan_run_attempted',[])) if run_id and state.get('scan_run_id')==run_id else set()
    return {'attempts_by_ticker':attempts,'scan_run_id':run_id,
            'scan_run_attempted':sorted((seen | attempted) & allowed) if run_id else []}


def choose(catalog, existing, state, batch_size, rotation_fn=None, revisit_limit=0, *, run_id=None):
    from qp_universe_r18 import eligible
    cat=eligible(catalog).drop_duplicates('ticker',keep='last').copy()
    # A scheduled run contains several consecutive batch invocations. Never issue
    # the same symbol request again within that run, even after a failed response.
    if run_id and state.get('scan_run_id')==run_id:
        cat=cat.loc[~cat.ticker.isin(state.get('scan_run_attempted',[]))].copy()
    n=min(max(1,int(batch_size)),len(cat))
    if not n:
        return cat,{}, {'균등 최신성 순환':0,'기존 우수 후보':0}
    old=existing[['ticker','scanned_at_utc']].drop_duplicates('ticker',keep='last') if not existing.empty and {'ticker','scanned_at_utc'}.issubset(existing.columns) else pd.DataFrame(columns=['ticker','scanned_at_utc'])
    cat=cat.merge(old,on='ticker',how='left')
    cat['_stamp']=pd.to_datetime(cat.scanned_at_utc,utc=True,errors='coerce')
    prior=state.get('attempts_by_ticker',{})
    if isinstance(prior,dict):
        attempts=pd.to_datetime(cat.ticker.map(prior),format='mixed',utc=True,errors='coerce')
        cat['_stamp']=cat['_stamp'].where(attempts.isna() | cat['_stamp'].gt(attempts),attempts)
    # Never-attempted symbols, then oldest actual attempts, independently by market.
    # A failed request does not turn into fresh price data or block future runs.
    groups={m:g.sort_values(['_stamp','ticker'],na_position='first').reset_index(drop=True) for m,g in cat.groupby('market',sort=True)}
    picked=[]
    while len(picked)<n:
        progress=False
        for m in groups:
            if len(picked)>=n: break
            if len(groups[m]):
                picked.append(groups[m].iloc[0]); groups[m]=groups[m].iloc[1:]; progress=True
        if not progress: break
    out=pd.DataFrame(picked).drop(columns=['_stamp','scanned_at_utc'],errors='ignore').reset_index(drop=True)
    out['selection_group']='균등 최신성 순환'
    return out, state.get('market_cursors',{}), {'균등 최신성 순환':len(out),'신규 순환 발굴':len(out),'기존 우수 후보':0}
