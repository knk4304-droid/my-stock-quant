"""Shared deterministic ranking; challenger is research-only until forward validation."""
import numpy as np
import pandas as pd
VERSION='R26-baseline'
FIELDS=['score','return_5d_pct','return_20d_pct','volatility_annual']
ENTRY_ACTIVE={'적극매수','분할매수'}
ENTRY_KNOWN=ENTRY_ACTIVE|{'관망','매수보류'}
def entry_condition(frame):
    """Classify existing verified judgments; retain the old timing band as an extra filter."""
    judgment=frame.get('entry_judgment',pd.Series(index=frame.index,dtype=object))
    reason=frame.get('entry_reason',pd.Series(index=frame.index,dtype=object))
    valid=judgment.isin(ENTRY_KNOWN)&reason.map(lambda x:isinstance(x,str) and bool(x.strip()))
    r5=pd.to_numeric(frame.get('return_5d_pct',pd.Series(index=frame.index,dtype=float)),errors='coerce')
    qualified=valid&judgment.isin(ENTRY_ACTIVE)&r5.between(-7,8,inclusive='left')
    status=pd.Series('재검증 필요',index=frame.index,dtype=object)
    status.loc[valid&judgment.ne('매수보류')]='추가 관찰 필요'
    status.loc[valid&judgment.eq('매수보류')]='매수보류'
    status.loc[qualified]='진입 조건 충족'
    return status

def detail_alignment(row, report):
    """Reject a different identity/date; show explicit, separate calculation basis otherwise."""
    ticker=str(row.get('ticker','')).upper()
    actual=str(report.get('조회 티커','')).upper()
    if not ticker or actual!=ticker:
        return False,'추천 종목과 상세 조회 종목이 다르거나 상세 코드가 미확인입니다.'
    try:
        date=pd.Timestamp(row['asof_price']).date()
        detail_date=pd.Timestamp(report['기준일']).date()
        if pd.isna(date) or pd.isna(detail_date) or date!=detail_date:
            return False,'추천 거래일과 상세 거래일이 달라 동일한 분석으로 표시하지 않습니다.'
        a,b=float(row['close']),float(report['기준 종가'])
        if not (np.isfinite(a) and np.isfinite(b) and a>0 and b>0):
            raise ValueError('invalid quote')
    except (ValueError,TypeError,KeyError,OverflowError):
        return False,'추천 또는 상세의 기준 거래일·가격을 확인하지 못했습니다.'
    if not np.isclose(a,b,rtol=0,atol=0.000051):
        return True,f'추천 수정주가 {a:,.4f} / 상세 비수정 종가 {b:,.4f} · 데이터 조정 방식 또는 공급원 갱신 차이 가능'
    return True,'추천 수정주가와 상세 비수정 종가가 표시 정밀도 내 일치합니다.'

def rank(frame,period,entry=False,challenger=False):
    d=frame.copy()
    for k in FIELDS: d[k]=pd.to_numeric(d[k],errors='coerce') if k in d else np.nan
    d=d.loc[np.isfinite(d[FIELDS]).all(axis=1)&d.score.between(0,100)&d.volatility_annual.ge(0)].copy()
    r5=d.return_5d_pct.clip(-25,25); r20=d.return_20d_pct.clip(-40,40); v=d.volatility_annual.clip(0,3); t=d.score
    if period.startswith('단기'): s=.5*t+.8*r5-12*v
    elif period.startswith('스윙'): s=.6*t+.35*r5+.25*r20-10*v
    elif period.startswith('중기'): s=.7*t+.35*r20-10*v
    else: s=.8*t+.15*r20-18*v
    if challenger:
        # Remove explicit duplicated 20-day return; reward acceleration and penalize extremes.
        accel=(r5-r20/4).clip(-10,10)
        w=1 if period.startswith('단기') else .6 if period.startswith('스윙') else .25 if period.startswith('중기') else 0
        s=t+w*accel-8*v-1.5*(r5-8).clip(lower=0)-(-r5-7).clip(lower=0)
    d['추천 참고점수']=s.round(1); d['ranking_score']=s; d['점수 입력 완전성']='4/4'
    if entry:
        r=d.return_5d_pct.clip(-20,20)
        d['매수관찰점수']=(.45*t+.6*r+.2*d.return_20d_pct.clip(-30,30)-12*v-1.5*(r-5).clip(lower=0)).round(2)
        d['진입상태']=entry_condition(d)
        d['진입조건충족']=d['진입상태'].eq('진입 조건 충족')
        d['_entry_order']=d['진입상태'].map({'진입 조건 충족':3,'추가 관찰 필요':2,'매수보류':1,'재검증 필요':0})
    keys=['_entry_order','매수관찰점수','ranking_score'] if entry else ['ranking_score']
    if 'ticker' in d: keys.append('ticker')
    return d.sort_values(keys,ascending=[k=='ticker' for k in keys],kind='mergesort').drop(columns=['_entry_order'],errors='ignore')


def challenger_components(row, period):
    r5=float(np.clip(row['return_5d_pct'],-25,25)); r20=float(np.clip(row['return_20d_pct'],-40,40)); v=float(np.clip(row['volatility_annual'],0,3))
    w=1 if period.startswith('단기') else .6 if period.startswith('스윙') else .25 if period.startswith('중기') else 0
    return {'기술점수':float(row['score']), '상승 가속 기여':w*float(np.clip(r5-r20/4,-10,10)), '변동성 감점':-8*v, '과열 감점':-1.5*max(r5-8,0), '급락 감점':-max(-r5-7,0)}

LOW_VOL_GUARD = 'LV2'
DIRECT={'최근 5일 수익률순':'return_5d_pct','최근 20일 수익률순':'return_20d_pct','낮은 변동성순':'volatility_annual'}
ENTRY_MODE='현재매수유망순'

def option_rank(frame,period,mode):
    """One ordering for refresh priority and the verified display pool."""
    from qp_patterns import MODES, rank_pattern
    if frame.empty: return frame.copy()
    d=rank(frame,period,entry=mode==ENTRY_MODE,challenger=mode=='추세·위험균형순')
    if mode in MODES:
        return rank_pattern(d,mode)
    if mode==ENTRY_MODE:
        return d.loc[d['진입조건충족']].copy()
    if mode in DIRECT:
        col=DIRECT[mode]
        if col=='volatility_annual' and {'market','asset_type'} <= set(d):
            # Flat stored prices without the OHLCV-dependent assessment cannot
            # establish low volatility. Keep such rows available for refresh.
            domestic=d.market.isin(['KOSPI','KOSDAQ']) & d.asset_type.eq('STOCK')
            flat=d[['volatility_annual','return_5d_pct','return_20d_pct']].eq(0).all(axis=1)
            held=domestic & flat & entry_condition(d).eq('재검증 필요')
            activity=pd.to_numeric(d.get('volume_positive_bars_20',pd.Series(index=d.index,dtype=float)),errors='coerce')
            inactive=domestic & activity.eq(0).fillna(False)
            d=d.loc[~(held | inactive)].copy()
            d.attrs['flat_unverified_count']=int((held & ~inactive).sum())
            d.attrs['inactive_count']=int(inactive.sum())
        d=d.sort_values(col,ascending=col=='volatility_annual',kind='stable').copy()
        d['ranking_score']=d[col]*(100 if col=='volatility_annual' else 1)
    elif mode not in ('종합점수순','추세·위험균형순'):
        raise ValueError('unknown ranking mode')
    return d

def refresh_priority(frame,period,mode):
    priority=option_rank(frame,period,mode)
    # Missing indicators can be retried, but never promoted to live results.
    return pd.concat([priority[['ticker']],frame[['ticker']]]).drop_duplicates('ticker').merge(
        frame.drop_duplicates('ticker'),on='ticker',how='left',sort=False)

def option_description(period,mode):
    idx=next((i for i,p in enumerate(('단기','스윙','중기')) if period.startswith(p)),3)
    if mode in DIRECT: return mode+' · 실제 지표(%) 기준, 변동성은 낮은 순'
    if mode==ENTRY_MODE:
        return '진입 조건 충족만 · 기술×0.45 + 5일×0.6 + 20일×0.2 − 변동성×12 − 5일 5% 초과분×1.5 · 수익률 ±20/30% 제한, 동점은 기간별 종합점수순'
    if mode=='추세·위험균형순':
        return f'기술 + 가속×{(1,.6,.25,0)[idx]} − 변동성×8 − 과열×1.5 − 급락 · 가속은 5일−20일/4 (±10), 과열 8% 초과, 급락 −7% 미만'
    if mode=='종합점수순':
        return ('기술×0.5 + 5일×0.8 − 변동성×12','기술×0.6 + 5일×0.35 + 20일×0.25 − 변동성×10','기술×0.7 + 20일×0.35 − 변동성×10','기술×0.8 + 20일×0.15 − 변동성×18')[idx]
    return {'반등유망순':'낙폭 20 · 지지 근접 25 · 회복 25 · 거래량 10 · 손익비 20',
            '눌림목매수유망순':'추세 25 · 이평 근접 20 · 조정 15 · 회복 15 · 거래량 10 · 손익비 15',
            '추세돌파유망순':'돌파폭 25 · 거래량 20 · 회복 20 · 추세 15 · 저항 근접 10 · 손익비 10'}[mode]
