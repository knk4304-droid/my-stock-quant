"""Observe completed exchange sessions on the scanner's adjusted-close basis.
Never revise a recorded baseline or an existing observation.
"""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import math
import os

import pandas as pd
from exchange_calendars import get_calendar as load_calendar
from qp_current_gate_r60 import exchange_zone

get_calendar = lru_cache(maxsize=2)(load_calendar)
DATA = Path(__file__).resolve().parent / 'market_scan_data'
HORIZONS = (1, 5, 20)


def fields(h):
    return f'close_{h}d', f'return_{h}d_pct', f'date_{h}d'


@lru_cache(maxsize=1024)
def sessions(market, entry):
    cal = get_calendar(market)
    if not cal.is_session(entry):
        return ()
    return tuple(cal.sessions_window(entry, 21))


def due_groups(df, now):
    groups = {}
    for idx, row in df.iterrows():
        ticker = row['ticker']
        if not ticker or all(row[fields(h)[1]] for h in HORIZONS):
            continue
        market = 'XKRX' if exchange_zone(ticker) == 'Asia/Seoul' else 'XNYS'
        try:
            entry = pd.Timestamp(row['entry_date'])
            price = float(row['entry_close'])
            recorded = pd.to_datetime(row['recorded_at_utc'], utc=True)
            if pd.isna(recorded) or pd.isna(entry) or not math.isfinite(price) or price <= 0:
                continue
            days = sessions(market, entry)
            if not days or recorded < get_calendar(market).session_close(entry):
                continue
            # A later snapshot can refer to an older scan. Do not backfill outcomes
            # already known when it was recorded, or overwrite partial triplets.
            targets = [h for h in HORIZONS if days[h] < now
                       and recorded < get_calendar(market).session_close(days[h])
                       and not any(row[k] for k in fields(h))]
        except (ValueError, TypeError, OverflowError, IndexError):
            continue
        if targets:
            groups.setdefault(ticker, []).append((idx, price, days, targets))
    return groups


def query_order(groups, cap, now):
    # Move the bounded window each weekday so blocked names cannot monopolize it.
    names = sorted(groups)
    if len(names) <= cap:
        return names
    day = now.date()
    slot = (day.toordinal() - 1) // 7 * 5 + day.weekday()
    offset = (slot % math.ceil(len(names) / cap)) * cap
    return (names[offset:] + names[:offset])[:cap]


def apply_bars(df, ticker, rows, bars, skipped):
    bars = bars[['Close','Volume']].apply(pd.to_numeric, errors='coerce')
    ix = pd.DatetimeIndex(bars.index)
    if ix.tz is not None:
        ix = ix.tz_convert(exchange_zone(ticker)).tz_localize(None)
    bars.index = ix.normalize()
    if not bars.index.is_unique:
        skipped['duplicate_session'] += len(rows)
        return 0
    valid = bars.apply(lambda s: s.map(math.isfinite) & s.gt(0)).all(axis=1)
    close = bars.loc[valid, 'Close']
    updated = 0
    for idx, price, days, targets in rows:
        if days[0] not in close:
            skipped['missing_or_inactive_entry'] += 1
            continue
        # market_batch_v90 stores round(last, 4). A percentage tolerance
        # would blend an old basis with a newly dividend-adjusted close.
        if round(float(close[days[0]]), 4) != price:
            skipped['basis_changed'] += 1
            continue
        for h in targets:
            if not all(day in close for day in days[1:h+1]):
                skipped['missing_session'] += 1
                continue
            px = round(float(close[days[h]]), 4)
            if px <= 0:
                continue
            values = px, round((px / price - 1) * 100, 2), days[h].date().isoformat()
            for field, value in zip(fields(h), values):
                df.at[idx, field] = str(value)
            updated += 1
    return updated


def _today():
    return pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()


def update_forward_returns(max_tickers=None):
    path = DATA / 'recommendation_history.csv'
    if not path.exists():
        return 'No recommendation history yet'
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')
    if df.empty:
        return 'No recommendations yet'
    for h in HORIZONS:
        for field in fields(h):
            if field not in df.columns:
                df[field] = ''
    now = _today()
    groups = due_groups(df, now)
    if not groups:
        return 'No due observations'
    import yfinance as yf
    cap = min(40, max(1, int(max_tickers or os.getenv('VALIDATION_MAX_TICKERS', '40'))))
    updated = 0
    skipped = Counter()
    names = query_order(groups, cap, now)
    for ticker in names:
        rows = groups[ticker]
        first = min(row[2][0] for row in rows)
        try:
            bars = yf.Ticker(ticker).history(start=(first - pd.Timedelta(days=3)).date().isoformat(),
                end=(now + pd.Timedelta(days=1)).date().isoformat(), auto_adjust=True, timeout=12)
            if bars is None or bars.empty:
                skipped['no_bars'] += len(rows)
                continue
            updated += apply_bars(df, ticker, rows, bars, skipped)
        except Exception as exc:
            print(f'Validation skipped {ticker}: {type(exc).__name__}')
    if updated:
        df.to_csv(path, index=False, encoding='utf-8-sig')
    return (f'Queried {len(names)} tickers of {len(groups)} due; filled {updated} '
            f'horizon observations; skipped {dict(skipped)}')


if __name__ == '__main__':
    print(update_forward_returns())
