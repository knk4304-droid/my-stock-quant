"""Validate actual exchange-session OHLCV, without imputing missing observations."""
from functools import lru_cache
import numpy as np
import pandas as pd

MIN_HISTORY=65

def verified_marker(frame):
    """Legacy rows lack proof that each required session was present."""
    marker=frame.get('session_history_verified',pd.Series(False,index=frame.index))
    return marker.map(lambda v: str(v).lower()=='true')

def local_dates(frame,zone):
    ix=pd.DatetimeIndex(frame.index)
    if ix.tz is not None:
        ix=ix.tz_convert(zone).tz_localize(None)
    return ix.normalize()

def contiguous_daily_bars(frame, sessions, *, zone, minimum=MIN_HISTORY):
    """Select only an unbroken suffix; an interior gap in the required window blocks scoring."""
    if frame is None or frame.empty:
        raise ValueError('insufficient price history')
    required=['Close','High','Low','Volume']
    if not set(required).issubset(frame.columns):
        raise ValueError('incomplete completed-session history')
    expected=pd.DatetimeIndex(sessions)
    if expected.tz is not None: expected=expected.tz_localize(None)
    expected=expected.normalize()
    if len(expected)<minimum or not expected.is_unique or not expected.is_monotonic_increasing:
        raise ValueError('insufficient price history')
    dates=local_dates(frame,zone)
    d=frame[required].copy()
    d.index=dates
    d=d.loc[d.index.isin(expected)]
    duplicate=d.index[d.index.duplicated(keep=False)]
    d=d.loc[~d.index.isin(duplicate)].apply(pd.to_numeric,errors='coerce').reindex(expected)
    tol=d.Close.abs()*1e-6
    valid=(np.isfinite(d).all(axis=1)&d.Close.gt(0)&d.High.gt(0)&d.Low.gt(0)&d.High.ge(d.Low)&
           d.Close.le(d.High+tol)&d.Close.ge(d.Low-tol)&d.Volume.ge(0))
    if not valid.iloc[-1]:
        raise ValueError('latest completed session missing')
    if not valid.tail(minimum).all():
        raise ValueError('incomplete completed-session history')
    # Older gaps may not affect current fixed windows, but do not bridge them with the EMA.
    missing=np.flatnonzero(~valid.to_numpy())
    start=int(missing[-1])+1 if len(missing) else 0
    return d.iloc[start:].copy()

@lru_cache(maxsize=64)
def calendar_sessions(calname, first_day, last_day):
    from exchange_calendars import get_calendar
    cal=get_calendar(calname)
    sessions=cal.sessions_in_range(pd.Timestamp(first_day),pd.Timestamp(last_day))
    if calname=='XKRX':
        from qp_current_gate_r60 import KR_CONFIRMED_CLOSURES
        sessions=sessions[~sessions.strftime('%Y-%m-%d').isin(KR_CONFIRMED_CLOSURES)]
    return sessions

def validate_history(frame,ticker,now,*,minimum=MIN_HISTORY):
    from qp_current_gate_r60 import exchange_zone, latest_completed_session
    if frame is None or frame.empty:
        raise ValueError('insufficient price history')
    zone=exchange_zone(ticker)
    calname='XKRX' if zone=='Asia/Seoul' else 'XNYS'
    expected=latest_completed_session(ticker,now)
    local=local_dates(frame,zone)
    prior=local[local<=pd.Timestamp(expected)]
    if len(prior)==0:
        raise ValueError('latest completed session missing')
    first=prior.min().date()
    sessions=calendar_sessions(calname,first,expected)
    return contiguous_daily_bars(frame,sessions,zone=zone,minimum=minimum)
