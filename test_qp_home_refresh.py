import pandas as pd
from streamlit.testing.v1 import AppTest

import market_batch_v90
import qp_home_r12
import simple_dashboard
import yfinance
from qp_current_gate_r60 import latest_completed_session


def test_empty_saved_scores_refresh_catalog_and_never_reuse_failed_ranking(monkeypatch, tmp_path):
    class OfflineQuote:
        def __init__(self, ticker):
            pass

        def history(self, **kwargs):
            return pd.DataFrame()

    calls = []
    fail = False

    def scan_one(ticker, *, completed_at):
        calls.append(ticker)
        if fail:
            return None
        return {'close': 100, 'score': 80, 'return_5d_pct': 2, 'return_20d_pct': 4,
                'volatility_annual': .15, 'asof_price': str(latest_completed_session(ticker, completed_at)), 'session_history_verified': True}

    pd.DataFrame([('AAPL', 'Apple', 'NASDAQ', 'STOCK')],
                 columns=['ticker', 'name', 'market', 'asset_type']).to_csv(tmp_path/'catalog.csv', index=False)
    monkeypatch.setattr(yfinance, 'Ticker', OfflineQuote)
    monkeypatch.setattr(market_batch_v90, 'scan_one', scan_one)
    monkeypatch.setattr(qp_home_r12, 'fetch_news', lambda *args, **kwargs: ([], None))
    monkeypatch.setattr(qp_home_r12, 'DATA', tmp_path)
    monkeypatch.setattr(simple_dashboard, 'DATA', tmp_path)

    app = AppTest.from_file('app.py', default_timeout=20).run()
    assert not app.exception
    assert any('최신 가격 기준 재평가 1개' in message.value for message in app.success)
    assert calls == ['AAPL']
    cards = [m.value for m in app.markdown if '<div class="qp-rank-card">' in m.value]
    assert len(cards) == 1
    assert all(label in cards[0] for label in ('Apple', '추천점수', '기술점수', '일봉 가격', '매수판단', 'target="_blank"'))
    assert any(b.label == '상세 분석' for b in app.button)

    fail = True
    app.button(key='qp_refresh_market').click().run()
    assert not app.exception
    assert not app.success
    assert any('현재 검증된 추천 후보가 없습니다' in message.value for message in app.warning)
    assert calls == ['AAPL', 'AAPL']

    app.radio(key='qp_unified_mode').set_value('🔎 관심종목 검색').run()
    app.text_input[0].set_value('Apple')
    next(button for button in app.button if button.label == '관심종목 분석').click().run()
    assert not app.exception
    assert any('충분한 일별 시세를 확보하지 못했습니다' in message.value for message in app.warning)


def test_live_rate_limit_stops_new_requests_and_cooldown_survives_user_refresh(monkeypatch,tmp_path):
    class OfflineQuote:
        def __init__(self,ticker): pass
        def history(self,**kwargs): return pd.DataFrame()
    calls=[]
    def scan_one(ticker,*,completed_at):
        calls.append(ticker)
        if len(calls)==1: raise RuntimeError('HTTP 429')
        return {'close':100,'score':80,'return_5d_pct':2,'return_20d_pct':4,
                'volatility_annual':.15,'asof_price':str(latest_completed_session(ticker,completed_at)), 'session_history_verified':True}
    pd.DataFrame([(t,t,'NASDAQ','STOCK') for t in ['AAPL','NVDA','MSFT','GOOG','META','AMZN']],
                 columns=['ticker','name','market','asset_type']).to_csv(tmp_path/'catalog.csv',index=False)
    monkeypatch.setattr(yfinance,'Ticker',OfflineQuote)
    monkeypatch.setattr(market_batch_v90,'scan_one',scan_one)
    monkeypatch.setattr(qp_home_r12,'fetch_news',lambda *args,**kwargs:([],None))
    monkeypatch.setattr(qp_home_r12,'DATA',tmp_path)
    monkeypatch.setattr(simple_dashboard,'DATA',tmp_path)
    app=AppTest.from_file('app.py',default_timeout=30).run()
    assert not app.exception
    assert len(calls)==3
    assert any('15분 대기' in w.value for w in app.warning)
    assert app.session_state['qp_sample_pending']==3
    app.button(key='qp_refresh_market').click().run()
    assert not app.exception
    assert len(calls)==3
    assert any('15분 대기' in w.value for w in app.warning)
    assert app.session_state['qp_sample_requested']==0


def test_standalone_detail_rate_limit_starts_cooldown(monkeypatch,tmp_path):
    calls=[]
    class DetailLimitedQuote:
        def __init__(self,ticker): self.ticker=ticker
        def history(self,**kwargs):
            if kwargs.get('period')=='9mo':
                calls.append(self.ticker)
                assert kwargs['raise_errors']
                raise RuntimeError('HTTP 429')
            return pd.DataFrame()
    def scan_one(ticker,*,completed_at):
        return {'close':100,'score':80,'return_5d_pct':2,'return_20d_pct':4,
                'volatility_annual':.15,'asof_price':str(latest_completed_session(ticker,completed_at)), 'session_history_verified':True}
    pd.DataFrame([('0132D0.KS','KoAct Kculture','KR ETF','ETF')],
                 columns=['ticker','name','market','asset_type']).to_csv(tmp_path/'catalog.csv',index=False)
    monkeypatch.setattr(yfinance,'Ticker',DetailLimitedQuote)
    monkeypatch.setattr(market_batch_v90,'scan_one',scan_one)
    monkeypatch.setattr(qp_home_r12,'fetch_news',lambda *args,**kwargs:([],None))
    monkeypatch.setattr(qp_home_r12,'DATA',tmp_path)
    monkeypatch.setattr(simple_dashboard,'DATA',tmp_path)
    app=AppTest.from_file('app.py',default_timeout=30).run()
    assert not app.exception
    app.radio(key='qp_unified_mode').set_value('🔎 관심종목 검색').run()
    app.text_input[0].set_value('0132D0')
    next(b for b in app.button if b.label=='관심종목 분석').click().run()
    assert not app.exception
    assert calls==['0132D0.KS']  # never try opposite exchange after rate-limit
    assert any('요청 제한(429)' in w.value for w in app.warning)
    assert app.session_state['qp_quote_cooldown_until']
    next(b for b in app.button if b.label=='관심종목 분석').click().run()
    assert not app.exception
    assert calls==['0132D0.KS']
    assert any('자동 대기' in w.value for w in app.warning)
