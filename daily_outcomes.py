"""Read-only reference returns. A stored rank is not proof of execution."""
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import exchange_calendars as xc


@lru_cache(None)
def window(market, date, horizon):
    cal = xc.get_calendar(market)
    day = cal.date_to_session(date, direction='none')
    target = cal.session_offset(day, horizon)
    return (cal.session_close(day), cal.session_open(cal.next_session(day)),
            str(target.date()), cal.session_close(target))


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError
    return number


def classify(row, horizon, now):
    try:
        market = {'KOSPI':'XKRX', 'KOSDAQ':'XKRX', 'NASDAQ':'XNYS',
                  'NYSE/OTHER':'XNYS'}[row['market']]
        if not row['ticker'] or not 1 <= int(row['rank']) <= 20:
            raise ValueError
        entry = positive(row['entry_close'])
        recorded = datetime.fromisoformat(row['recorded_at_utc'])
        close, next_open, date, due = window(market, row['entry_date'], horizon)
        if not close <= recorded < next_open or recorded > now:
            return 'timing_hold', None
        if due > now:
            return 'pending', None
        if horizon not in (1, 5, 20):
            return 'unsupported', None
        fields = [row[f'date_{horizon}d'], row[f'close_{horizon}d'],
                  row[f'return_{horizon}d_pct']]
        if not any(fields):
            return 'missing', None
        gross = positive(fields[1]) / entry - 1
        if fields[0] != date or not abs(float(fields[2])-100*gross) <= .005001:
            return 'inconsistent', None
        return 'observed', gross
    except (ValueError, TypeError, KeyError, OverflowError):
        return 'invalid', None


def audit(rows, now):
    groups = defaultdict(Counter)
    records = defaultdict(list)
    for row in rows:
        records[row['ticker'], row['period'], row['entry_date']].append(row)
    for batch in records.values():
        row = min(batch, key=lambda r: r['recorded_at_utc'])
        conflict = len({(r['market'], r['entry_close']) for r in batch}) > 1
        for h in (1, 3, 5, 10, 20, 60):
            state, gross = classify(row, h, now)
            if conflict or len({r.get(f'close_{h}d') for r in batch if r.get(f'close_{h}d')}) > 1:
                state, gross = 'duplicate_hold', None
            for label in ('all', row['market']+'/'+row['period'],
                          'rank1-5' if row['rank'] in ('1','2','3','4','5') else 'rank6+'):
                stats = groups[f'{h}/{label}']
                stats[state] += 1
                if gross is not None:
                    # Stress scenario only: 20bp costs and 5bp slippage each way.
                    net = (1+gross)*.9975/1.0025-1
                    stats['gross_pct_sum'] += gross*100
                    stats['net_pct_sum'] += net*100
                    stats['gross_positive' if gross > 0 else 'gross_nonpositive'] += 1
                    stats['net_positive' if net > 0 else 'net_nonpositive'] += 1
                    if gross > 0 >= net:
                        stats['lost_to_friction'] += 1
    for stats in groups.values():
        due = stats['observed']+stats['missing']+stats['inconsistent']
        if due:
            stats['coverage_pct'] = round(100*stats['observed']/due, 2)
        if stats['observed']:
            for key in ('gross','net'):
                stats[key+'_mean_pct'] = round(stats.pop(key+'_pct_sum')/stats['observed'], 4)
    return dict(asof=now.isoformat(), rows=len(rows), unique_keys=len(records), groups=groups,
                limits='기록 종가 기준 참고치. 20bp 비용+5bp 슬리피지 편도 가정. 체결·배당·수정주가·벤치마크 미확인. 기간 간 중복 가능',
                guidance='timing_hold는 기록 시각 확인, missing은 동일 기준 종가 재검증, lost_to_friction은 비용 민감도 확인. 전략 자동 변경 금지')


if __name__ == '__main__':
    with open('market_scan_data/recommendation_history.csv', encoding='utf-8-sig', newline='') as src:
        result = audit(list(csv.DictReader(src)), datetime.now(timezone.utc))
    if not result['rows']:
        raise ValueError('추천 이력 없음')
    Path('outcomes.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    for key, value in result['groups'].items():
        if key.endswith('/all'):
            print(key, dict(value))
