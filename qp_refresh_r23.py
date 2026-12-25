"""Bounded on-demand refresh; never writes historical recommendations."""
import re
import math
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
from qp_current_gate_r60 import has_current_price


def resolve_catalog(raw, catalog):
    raw=raw.strip(); normalized=re.sub(r'\s+', '', raw).casefold()
    if not normalized: return ''
    matches=set()
    for row in catalog.itertuples():
        ticker=str(row.ticker).upper()
        if normalized in {re.sub(r'\s+', '', str(row.name)).casefold(),ticker.casefold()} or (ticker.endswith(('.KS','.KQ')) and re.fullmatch(r'[0-9][0-9A-Z]{5}',raw,re.I) and ticker.split('.')[0]==raw.upper()):
            matches.add(ticker)
    if len(matches)==1: return matches.pop()
    if len(matches)>1: return ''
    return raw.upper() if re.fullmatch(r'[A-Za-z][A-Za-z0-9.\-]{0,14}|[0-9][0-9A-Z]{5}\.(?:KS|KQ)',raw,re.I) else ''


def refresh_candidates(frame, fetch, limit=20, now=None):
    """Only successful fresh candidates enter the refreshed ranking."""
    now=pd.Timestamp.now(tz='UTC') if now is None else pd.to_datetime(now, utc=True)
    from qp_quote_limits import failure_category, QUOTE_WAVE_SIZE
    candidates=frame.head(limit).copy(); rows=[]; failed=[]; attempted=0; rate_limited=False
    def one(row):
        try:
            result=fetch(str(row['ticker']))
            if not result or not all(math.isfinite(float(result[k])) for k in ('score','close','return_5d_pct','return_20d_pct','volatility_annual')): return None, 'invalid_or_empty'
            if not 0 <= float(result['score']) <= 100 or float(result['close']) <= 0 or float(result['volatility_annual']) < 0: return None, 'invalid_or_empty'
            if not has_current_price(row['ticker'], result['asof_price'], now): return None, 'stale_session'
            # Never inherit a previous pattern or entry assessment from the catalog row.
            pattern_fields=('rebound','pullback','breakout','entry_judgment','entry_reason','entry_rsi','entry_risk_pct','entry_rr')
            return {**row,**dict.fromkeys(pattern_fields,float('nan')),'session_history_verified':False,**result,'scanned_at_utc':now}, None
        except Exception as exc: return None, failure_category(f'{type(exc).__name__}: {exc}')
    failures={}
    with ThreadPoolExecutor(max_workers=QUOTE_WAVE_SIZE) as pool:
        for start in range(0,len(candidates),QUOTE_WAVE_SIZE):
            wave=candidates.iloc[start:start+QUOTE_WAVE_SIZE].to_dict('records')
            attempted+=len(wave)
            for row,(result,reason) in zip(wave,pool.map(one,wave)):
                if result is None:
                    failed.append(row['ticker']); failures[row['ticker']]=reason
                else: rows.append(result)
            if 'rate_limit' in failures.values():
                rate_limited=True
                break
            if attempted<len(candidates):
                from qp_quote_limits import QUOTE_WAVE_PAUSE_SECONDS
                import time
                time.sleep(QUOTE_WAVE_PAUSE_SECONDS)
    result=pd.DataFrame(rows,columns=pd.Index(list(dict.fromkeys([*candidates.columns,*(k for row in rows for k in row)]))).union(['asof_price','scanned_at_utc','close','score','return_5d_pct','return_20d_pct','volatility_annual'],sort=False))
    result.attrs.update(attempted=attempted,deferred=len(candidates)-attempted,
                        rate_limited=rate_limited,failure_categories=failures)
    return result,failed


def expected_weekday(now, domestic):
    local=pd.Timestamp(now).tz_convert('Asia/Seoul' if domestic else 'America/New_York')
    day=local.normalize()
    if local.hour < (9 if domestic else 10): day-=pd.Timedelta(days=1)
    while day.weekday()>=5: day-=pd.Timedelta(days=1)
    return day.date()
