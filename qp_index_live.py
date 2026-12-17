"""Display-only intraday index quotes; never feed partial bars into rankings."""
import pandas as pd
from qp_current_gate_r60 import exchange_zone, latest_completed_session, completed_bars

def index_quote(ticker, fetch, now=None):
    now = pd.Timestamp.now(tz='UTC') if now is None else pd.to_datetime(now,utc=True)
    zone = exchange_zone(ticker)
    def clean(frame):
        s = pd.to_numeric(frame['Close'], errors='coerce').dropna().sort_index()
        return s[s.gt(0) & s.lt(float('inf'))]
    daily = clean(completed_bars(fetch(period='10d', interval='1d'), ticker, now))
    if daily.empty: raise ValueError('종가 미확보')
    day = daily.index[-1].date()
    expected = latest_completed_session(ticker, now)
    price = float(daily.iloc[-1]); change = 100*(price/float(daily.iloc[-2])-1) if len(daily)>1 else None
    status = '최근 확정 일봉' if day == expected else '지연 · 이전 종가'
    asof = str(day)
    from exchange_calendars import get_calendar
    cal = get_calendar('XKRX' if zone=='Asia/Seoul' else 'XNYS')
    local_day = now.tz_convert(zone).date()
    if cal.is_session(local_day):
        session = cal.date_to_session(local_day)
        if cal.session_open(session) <= now < cal.session_close(session):
            status = '장중 지수 미확보 · 이전 종가'
            try:
                bars = clean(fetch(period='1d', interval='5m'))
                if not bars.empty and bars.index.tz is not None:
                    stamp = bars.index[-1].tz_convert('UTC')
                    if cal.session_open(session) <= stamp <= now and day == expected:
                        price = float(bars.iloc[-1]); change = 100*(price/float(daily.iloc[-1])-1)
                        asof = stamp.tz_convert('Asia/Seoul').strftime('%Y-%m-%d %H:%M KST')
                        status = '장중 5분봉 · 지연 가능' if now-stamp <= pd.Timedelta(minutes=20) else '장중 5분봉 · 지연'
            except Exception:
                # An unavailable intraday feed must retain an explicit failure state.
                pass
    if day != expected:
        raise ValueError(f'최신 확정 거래일 미확보: {day} (필요: {expected})')
    if status in ('장중 지수 미확보 · 이전 종가', '장중 5분봉 · 지연'):
        raise ValueError(status)
    return price, change, asof, status


def naver_index_quote(ticker, fetch_json, now=None):
    import math
    now = pd.Timestamp.now(tz='UTC') if now is None else pd.to_datetime(now,utc=True)
    code = {'^KS11':'KOSPI','^KQ11':'KOSDAQ'}[ticker]
    data = fetch_json(code)
    market = data.get('stockExchangeType')
    if not isinstance(market,dict) or market.get('code') != {'KOSPI':'KS','KOSDAQ':'KQ'}[code] or market.get('zoneId') != 'Asia/Seoul' or data.get('itemCode') != code:
        raise ValueError('공급원 시장 불일치')
    stamp = pd.Timestamp(data['localTradedAt'])
    if stamp.tzinfo is None: stamp = stamp.tz_localize('Asia/Seoul')
    stamp = stamp.tz_convert('UTC')
    if stamp > now: raise ValueError('미래 시세')
    from exchange_calendars import get_calendar
    cal = get_calendar('XKRX')
    today = now.tz_convert('Asia/Seoul').date()
    active = False
    if cal.is_session(today):
        session = cal.date_to_session(today)
        active = cal.session_open(session) <= now < cal.session_close(session)
    day = stamp.tz_convert('Asia/Seoul').date()
    if active:
        if data.get('marketStatus') != 'OPEN':
            raise ValueError('네이버 장중 거래 상태 미확인')
        if day != today or stamp < cal.session_open(session) or now-stamp > pd.Timedelta(minutes=20):
            raise ValueError('네이버 장중 시세 지연')
    else:
        if day != latest_completed_session(ticker,now) or data.get('marketStatus') != 'CLOSE':
            raise ValueError('네이버 확정 종가 미확보')
        if stamp < cal.session_close(cal.date_to_session(day)):
            raise ValueError('네이버 종가 기준시각 미확보')
    price=float(str(data['closePrice']).replace(',',''))
    change=float(str(data['fluctuationsRatio']).replace(',',''))
    if not math.isfinite(price) or price<=0 or not math.isfinite(change):
        raise ValueError('네이버 시세 오류')
    return price,change,stamp.tz_convert('Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'),'네이버 금융 · '+('장중 지연 가능' if active else '확정 종가')

def quote_with_fallback(ticker, fetch, fetch_json, now=None):
    try:
        return index_quote(ticker,fetch,now)
    except Exception as primary:
        if ticker not in ('^KS11','^KQ11'): raise
        try:
            return naver_index_quote(ticker,fetch_json,now)
        except Exception as secondary:
            raise ValueError('Yahoo: '+type(primary).__name__+' / Naver: '+type(secondary).__name__) from None
