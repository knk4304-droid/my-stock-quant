"""Aggregate read-only diagnostics. No credentials, trade or publication clients."""
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

import exchange_calendars as xc

issues=set()
metrics={}
unknown=[]
previous={}
now=datetime.now(timezone.utc)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def number(x):
    if isinstance(x,bool):
        return None
    try:
        value=float(x)
        return value if math.isfinite(value) else None
    except (ValueError, TypeError, OverflowError):
        return None


def expected(market, instant):
    cal=xc.get_calendar('XKRX' if market=='KR' else 'XNYS')
    day=cal.date_to_session(instant.date(),direction='previous')
    if cal.session_close(day)>instant:
        day=cal.previous_session(day)
    return str(day.date()),str(cal.previous_session(day).date())


def freshness(market,day):
    latest,prior=expected(market,now)
    metrics[market+'/기준일']=[day,latest]
    if not day or day>latest or day<prior:
        issues.add(market+' 기준일 비정상')
    elif day!=latest:
        unknown.append(market+' 직전 회차 자료, 다음 게시 확인 필요')


def check(label,rows,held):
    if not rows:
        issues.add(label+' 후보 없음')
        return
    codes=set()
    scores=[]
    for row in rows:
        code=(row.get('market'),row.get('symbol') or row.get('ticker'))
        if not code[1] or code in codes:
            issues.add(label+' 코드 누락 또는 중복')
        codes.add(code)
        score=number(row.get('score'))
        if score is None or not 0<=score<=100:
            issues.add(label+' 점수 범위 오류')
        else:
            scores.append(score)
        close=number(row.get('close'))
        if close is None or close<=0:
            issues.add(label+' 종가 오류')
        if any(k in row for k in ('open','high','low')):
            o,h,l,c=[number(row.get(k)) for k in ('open','high','low','close')]
            if None in (o,h,l,c) or not 0<l<=min(o,c)<=max(o,c)<=h:
                issues.add(label+' OHLC 오류')
    ratio=sum(held(r) for r in rows)/len(rows)
    old=previous.get('metrics',{}).get(label,{})
    metrics[label]=dict(count=len(rows),unique=len(set(scores)),hold=round(ratio,4),
                        top20_unique=len(set(sorted(scores,reverse=True)[:20])))
    if len(rows)>=20:
        if len(set(scores))<len(rows)*.1:
            issues.add(label+' 점수 집중')
        if old.get('count',0)>=20 and ratio-old['hold']>=.20:
            issues.add(label+' 관망·보류 20%p 이상 증가')


def receipt(label,got,total):
    metrics[label+'/수신']=[got,total]
    if total and (got<0 or got>total or got/total<.8):
        issues.add(label+' 수신율 점검')


def run():
    global previous
    if Path('previous/quality.json').exists():
        previous=read('previous/quality.json')
    if Path('runs.json').exists():
        runs=[r for r in read('runs.json') if r['status']=='completed']
        if runs and runs[0]['conclusion']=='failure':
            issues.add('최근 예약 수집 실패')
        if not runs:
            unknown.append('완료된 예약 수집 확인 불가')
    try:
        audit()
    except Exception as e:
        issues.add('진단 입력 또는 형식 오류 '+type(e).__name__)
    unknown.append('수급 공식 단위·실수신 별도 검증 전. OHLC 미제공 행은 종가만 확인')
    new=sorted(issues-set(previous.get('issues',[])))
    result=dict(time=now.isoformat(),issues=sorted(issues),new=new,metrics=metrics,unverified=unknown)
    Path('quality.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    summary='### 추천 오류 점검\n'+('신규 오류: '+', '.join(new) if new else '신규 오류 없음')+'\n\n계속 확인 중: '+', '.join(sorted(issues-set(new)))+'\n\n확인 제한: '+', '.join(unknown)
    print(summary)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as out:
            print(summary,file=out)
    if any(i.startswith('진단 입력 또는 형식 오류') for i in issues) or (new and os.getenv('GITHUB_EVENT_NAME')=='schedule'):
        raise SystemExit(1)

def audit():
    import pandas as pd
    from qp_rank_r26 import entry_condition,option_rank
    from qp_strategy_menu import ordered_modes
    from qp_classic_r22 import chart_url
    state=read('market_scan_data/state.json')
    receipt('최근 스캔',state['succeeded'],state['attempted'])
    metrics['수집 실패 분류']=state.get('failure_categories',{})
    d=pd.read_csv('market_scan_data/scores.csv',dtype={'ticker':str})
    for market,mask in [('KR',d.ticker.str.endswith(('.KS','.KQ'))),('US',~d.ticker.str.endswith(('.KS','.KQ')))]:
        day=d.loc[mask,'asof_price'].max()
        freshness(market,day)
        f=d[mask & d.asof_price.eq(day)]
        check(market,f.to_dict('records'),lambda r:r.get('entry_judgment') in ('관망','매수보류'))
        for p in ['단기','스윙','중기']:
            for mode in ordered_modes(p):
                top=option_rank(f,p,mode).head(20)
                if mode=='현재매수유망순' and not entry_condition(top).eq('진입 조건 충족').all():
                    issues.add(market+' 진입 판정 불일치')
                if not top.empty and any(not chart_url(t) for t in top.ticker):
                    issues.add(market+' 차트 링크 누락')
    src=Path('qp_home_r12.py').read_text()
    if not all(s in src for s in ('option_rank(common','정렬항목','top=full.head(20)','flow_modes','추천 보류')):
        issues.add('옵션·표시 연결 점검')
    unknown.append('Streamlit 실제 브라우저 세션 별도 확인')

if __name__=='__main__':
    run()
