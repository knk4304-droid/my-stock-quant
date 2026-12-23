"""Private research-only investor flow display, with no technical-ranking fallback."""
import os
from datetime import date
from investor_flow_options import OPTIONS, INSTITUTION_OPTIONS
FLOW_MODES=(*OPTIONS,*INSTITUTION_OPTIONS)
LIMIT=100

def period_days(period):
    return next((n for prefix,n in [('단기',3),('스윙',10),('중기',20)] if str(period).startswith(prefix)),None)

def config():
    """Explicit opt-in only after authenticated receipt and currency-unit validation."""
    if os.getenv('QP_FLOW_RESEARCH_ENABLED') != '1':
        return None
    try:
        net=int(os.environ['QP_FLOW_NET_UNIT_KRW']); turnover=int(os.environ['QP_FLOW_TURNOVER_UNIT_KRW'])
        if net not in (1,1000,1000000) or turnover not in (1,1000,1000000):
            return None
        if not os.getenv('KIS_APP_KEY') or not os.getenv('KIS_APP_SECRET'):
            return None
    except (KeyError,ValueError):
        return None
    return {'net_unit_krw':net,'turnover_unit_krw':turnover}

def choose_symbols(tickers, expected_session):
    """Rotate bounded sample; state exactly what was sampled, rather than claim full coverage."""
    import re
    codes=sorted({s[:6] for s in tickers if isinstance(s,str) and re.fullmatch(r'[0-9]{6}\.(KS|KQ)',s)})
    if len(codes)>LIMIT:
        offset=(date.fromisoformat(expected_session).toordinal()*LIMIT)%len(codes)
        chosen=(codes[offset:]+codes[:offset])[:LIMIT]
    else:
        chosen=codes
    return chosen,len(codes)

def query_flow(tickers,sessions,expected_session,mode,period,settings=None,collector=None):
    if mode not in FLOW_MODES or period_days(period) is None:
        return {'status':'BLOCKED','reason':'unsupported','rows':[]}
    if settings is None:
        return {'status':'BLOCKED','reason':'unconfigured','rows':[]}
    n=period_days(period)
    if len(sessions)<max(20,2*n) or list(sessions)!=sorted(set(sessions)) or sessions[-1]!=expected_session:
        return {'status':'BLOCKED','reason':'calendar','rows':[]}
    symbols,total=choose_symbols(tickers,expected_session)
    if not symbols:
        return {'status':'BLOCKED','reason':'empty','rows':[]}
    if collector is None:
        from investor_flow_pipeline import collect_and_rank as collector
    try:
        result=collector(symbols,sessions,expected_session,option=mode,period=n,**settings)
    except Exception:
        return {'status':'BLOCKED','reason':'provider','rows':[],'sample':len(symbols),'universe':total}
    coverage=result.get('coverage',0)
    receipt=result.get('collection_coverage',0)
    # Provider failure/insufficient coverage cannot produce a displayed ranking.
    if result.get('status')!='RESEARCH_ONLY' or result.get('as_of')!=expected_session or coverage<.8 or receipt<.8:
        return {'status':'BLOCKED','reason':'coverage','rows':[],'sample':len(symbols),'universe':total,'coverage':coverage,'receipt':receipt}
    rows=result.get('rows',[])
    if any(r.get('symbol') not in symbols or r.get('as_of')!=expected_session for r in rows):
        return {'status':'BLOCKED','reason':'identity','rows':[],'sample':len(symbols),'universe':total}
    return {'status':'RESEARCH_ONLY','as_of':expected_session,'period':n,'rows':rows[:10], 'sample':len(symbols),'universe':total,'coverage':coverage,'receipt':receipt}

def show(st,tickers,expected_session,sessions,mode,period,market):
    st.markdown('### 외국인·기관 수급 관찰 (연구용)')
    st.caption('실제 수급만 표시하며 일반 기술점수·매수판단과 분리합니다. 성과 검증 전 정식 추천에 적용하지 않습니다.')
    if market not in ('전체','한국 주식'):
        st.warning('수급 미확보/검증 전: 국내 일반 주식만 지원하며 미국·ETF는 공급원 검증 전 표시하지 않습니다.')
        return
    settings=config()
    if settings is None:
        st.warning('수급 미확보/검증 전: 실제 수신 및 통화 단위 검증·연구 활성화 설정이 확인되지 않았습니다. 추천 결과를 임의로 생성하지 않습니다.')
        return
    if period_days(period) is None or not expected_session:
        st.warning('수급 미확보/검증 전: 지원 기간 또는 최근 확정 거래일을 확인할 수 없습니다.')
        return
    st.caption('최대 100개 최신 검증 국내 주식의 순환 표본을 대상으로 합니다. 전체 종목 순위가 아닙니다.')
    if not st.button('실제 수급 관찰 조회',key='qp_verified_flow_search'):
        return
    result=query_flow(tickers,sessions,expected_session,mode,period,settings=settings)
    if result['status']!='RESEARCH_ONLY':
        st.warning('수급 미확보/검증 전: 최신 거래일·수집율·종목 신원 또는 공급원 검증 실패. 결과 표시를 보류합니다.')
        if 'sample' in result:
            st.caption(f"표본 {result['sample']}개 / 검증 후보 {result['universe']}개 · 자료 확보율 {result.get('receipt',0):.1%}")
        return
    st.caption(f"기준 거래일 {result['as_of']} · KIS 실제 수급 · 최근 {result['period']} 거래일 · 표본 {result['sample']}/{result['universe']}개 · 확보율 {result['receipt']:.1%}")
    if not result['rows']:
        st.info('검증된 데이터 중 해당 수급 조건을 충족한 종목이 없습니다.')
        return
    rows=[{'종목코드':r['symbol'],'외국인 순매수(원)':r['foreign_net_krw'],'기관 순매수(원)':r['institution_net_krw'],'외국인 순매수/거래대금(%)':round(100*r['foreign_strength'],4)} for r in result['rows']]
    st.dataframe(rows,hide_index=True)
