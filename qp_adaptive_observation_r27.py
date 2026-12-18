"""Frozen research-only observation intervals from verified daily OHLCV. No orders or live strategy."""
import math
import numpy as np
import pandas as pd

ADAPTIVE_RESEARCH_ENABLED = False  # no deployment/promotion until independent costs-aware OOS evidence
PERIODS = {'단기': (5,10,.5,.15,3), '스윙': (10,20,.75,.2,10), '중기': (20,60,1.,.25,60)}
VERSION = 'adaptive-observation-r27-frozen-v1'
UNAVAILABLE = ('장중 현재가·분봉 VWAP','외국인/기관 수급','업종/지수 상대강도','뉴스/공시/실적/재무')
def unavailable(reason, *, regime='미확인', product_type='unknown', signal_date=None):
    return dict(status='unavailable', version=VERSION, regime=regime, product_type=product_type,
                signal_date=signal_date, reason=reason, zone1=None,zone2=None,stop=None,
                target1=None,target2=None,rr_net=None,breakout_confirmed=False,
                current_price=None, unavailable_factors=UNAVAILABLE,
                judgment='연구용 · 기존 매수 판단 유지')

def research_plan(frame, period, *, product_type='unknown', roundtrip_bps=50, expected_session=None):
    """Pure calculation on completed daily bars supplied by caller; no strategy or live-data substitution."""
    p=next((k for k in PERIODS if str(period).startswith(k)),None)
    if p is None: return unavailable('지원하지 않는 투자 기간',product_type=product_type)
    if product_type not in ('stock','etf','leveraged_etf','inverse_etf','unknown'):
        return unavailable('상품 유형 미확인')
    if product_type in ('unknown','leveraged_etf','inverse_etf'):
        return unavailable('상품 구조 미확인 또는 고위험 ETF 별도 검증 필요',product_type=product_type)
    try:
        cost=float(roundtrip_bps)/10000
        if not (math.isfinite(cost) and 0<=cost<.1): raise ValueError
        if frame is None or len(frame)<65 or not isinstance(frame.index,pd.DatetimeIndex): raise ValueError
        if not frame.index.is_monotonic_increasing or frame.index.normalize().has_duplicates or frame.index.hasnans: raise ValueError
        d=frame[['High','Low','Close','Volume']].tail(65).apply(pd.to_numeric,errors='coerce')
        if not np.isfinite(d.to_numpy()).all() or not (d[['High','Low','Close']]>0).all().all():raise ValueError
        if not ((d.High>=d.Close)&(d.Close>=d.Low)&(d.Volume>=0)).all():raise ValueError
        signal_date=d.index[-1].date().isoformat()
        if expected_session is not None and signal_date!=pd.Timestamp(expected_session).date().isoformat():
            return unavailable('최근 확정 거래일 불일치',product_type=product_type,signal_date=signal_date)
        c,h,l,v=d.Close,d.High,d.Low,d.Volume
        close=float(c.iloc[-1]); ma={n:float(c.tail(n).mean()) for n in (5,10,20,60)}
        atr=float(pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).tail(14).mean())
        prior20h=float(h.iloc[-21:-1].max()); prior20vol=float(v.iloc[-21:-1].mean())
        ret5=float(c.iloc[-1]/c.iloc[-6]-1)
        if not (math.isfinite(atr) and atr>0 and math.isfinite(prior20vol) and prior20vol>0): raise ValueError
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,AttributeError):
        return unavailable('65개 유효 확정 일봉/거래량 및 기준일 부족',product_type=product_type)
    if close<ma[20] and ma[20]<ma[60]: regime='하락 추세'
    elif atr/close>.07: regime='고변동'
    elif close>=prior20h: regime='저항 돌파'
    elif ret5>=.12: regime='단기 급등'
    elif ma[20]>=ma[60] and close>=ma[20] and close<=.97*prior20h: regime='상승 후 눌림목'
    elif close>=ma[20]>=ma[60]: regime='안정 상승'
    else: regime='횡보·박스권'
    if regime in ('하락 추세','고변동'):
        return unavailable('추세 회복 또는 변동성 안정 확인 전 관찰가격 미제시',regime=regime,product_type=product_type,signal_date=signal_date)
    window,slow,buffer,half,hold=PERIODS[p]
    support=float(l.iloc[-window-1:-1].min())
    if regime=='저항 돌파': anchor=prior20h
    elif regime=='단기 급등': anchor=max(prior20h,ma[5])
    elif regime in ('상승 후 눌림목','안정 상승'): anchor=max(ma[window],support)
    else: anchor=support
    a1=min(anchor,close-.25*atr)
    a2=min(a1-.75*atr,max(support,ma[slow]),close-.75*atr)
    z1=(a1-half*atr,a1+half*atr); z2=(a2-half*atr,a2+half*atr)
    stop=min(z2[0],support)-buffer*atr; t1=max(prior20h,close+atr); t2=t1+atr
    if not (0<stop<z2[0]<=z2[1]<z1[0]<=z1[1]<=close<t1<t2):
        return unavailable('합리적인 관찰 구간 순서 불충족',regime=regime,product_type=product_type,signal_date=signal_date)
    upper=z1[1]; loss=upper-stop+upper*cost; gain=t1-upper-upper*cost
    rr=gain/loss if loss>0 else float('nan')
    if (close-stop)/close>.1 or not math.isfinite(rr) or rr<1.5:
        return unavailable('기존 위험 기준 보호: 기준 종가 대비 손절거리 10% 초과 또는 비용 후 관찰 손익비 1.5 미만',regime=regime,product_type=product_type,signal_date=signal_date)
    # Volume confirms a daily breakout observation only. Retest, intraday and existing published judgment still required.
    breakout=bool(close>prior20h and float(v.iloc[-1])>=1.2*prior20vol)
    return dict(status='research_only',version=VERSION,regime=regime,product_type=product_type,
                signal_date=signal_date,period=p,hold_sessions=hold,close=close,current_price=None,
                zone1=z1,zone2=z2,stop=stop,target1=t1,target2=t2,rr_net=rr,
                expected_gain_pct=100*gain/upper,expected_loss_pct=100*loss/upper,
                roundtrip_bps=float(roundtrip_bps),stop_distance_pct=100*(close-stop)/close,
                atr14=atr,ma=ma,prior_high=prior20h,support=support,
                breakout_confirmed=breakout,breakout_condition='이전 20일 고점 상회 및 이전 20일 거래량 평균 1.2배 이상 이후 지지 재확인',
                reason='일봉 기반 조건부 구간 · 기존 매수보류를 해제하지 않음',
                judgment='연구용 · 기존 매수 판단 유지',unavailable_factors=UNAVAILABLE)

def product_type_from_catalog(frame, ticker):
    """Use only explicit catalog type, no stock/ETF fallback from ticker or unverified name."""
    try:
        rows=frame.loc[frame.ticker.astype(str).str.upper()==str(ticker).upper()]
        if len(rows)!=1:return 'unknown'
        typ=str(rows.iloc[0]['asset_type']).upper()
        name=str(rows.iloc[0]['name']).upper()
        if typ=='STOCK':return 'stock'
        if typ!='ETF' or not name.strip() or name=='NAN':return 'unknown'
        if any(x in name for x in ('인버스','INVERSE','BEAR','SHORT ETF','-1X','-2X','-3X')):return 'inverse_etf'
        if any(x in name for x in ('레버리지','LEVERAGE','2X','3X','ULTRA','BULL')):return 'leveraged_etf'
        # Ordinary ETF classification not verified by provider metadata alone.
        return 'unknown'
    except (AttributeError,KeyError,TypeError):return 'unknown'

def render_research(st, report, *, period=None, original_judgment=None):
    """Both recommendation and watchlist use same research renderer; unchanged production flag controls caller."""
    plans=report.get('적응형 관찰 연구')
    if not isinstance(plans,dict):return
    st.markdown('**적응형 관찰 구간 · 연구용(운영 판단 미반영)**')
    st.caption('장중 현재가 미확보 · 최근 확정 비수정 일봉 기준. 기존 추천·매수판단·가격을 대체하거나 해제하지 않습니다.')
    if original_judgment:st.caption('현재 기존 판정: '+str(original_judgment))
    p=next((k for k in PERIODS if str(period).startswith(k)),None)
    for name,plan in plans.items():
        if p and p!=name: continue
        st.caption(f"{name} · {plan.get('signal_date') or '기준일 미확인'} · {plan['regime']}")
        if plan['status']!='research_only':
            st.info(plan['reason']);continue
        def fmt(x):return f'{x:,.2f}'
        def zone(z):return f'{fmt(z[0])} ~ {fmt(z[1])}'
        st.write(f"확정 종가 {fmt(plan['close'])} · 1차 {zone(plan['zone1'])} · 2차 {zone(plan['zone2'])}")
        st.write(f"목표 {fmt(plan['target1'])} / {fmt(plan['target2'])} · 무효화 {fmt(plan['stop'])}")
        st.caption(f"1차 상단 기준 비용 {plan['roundtrip_bps']:g}bp 가정 · 예상 수익/손실 {plan['expected_gain_pct']:.2f}% / {plan['expected_loss_pct']:.2f}% · 손익비 {plan['rr_net']:.2f}")
        st.caption(plan['breakout_condition']+' · 현재 '+('돌파 거래량 확인, 지지 미검증' if plan['breakout_confirmed'] else '돌파 확인 전'))
    st.caption('미확보: '+', '.join(UNAVAILABLE)+' · 일봉 가격·거래량만 사용. 미래 수익률 보장 없음.')
