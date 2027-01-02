import unittest
import pandas as pd
from qp_rank_r26 import rank, entry_condition, detail_alignment

def sample():
    return pd.DataFrame([
        dict(ticker='hot',score=98,return_5d_pct=4,return_20d_pct=30,volatility_annual=.3,entry_judgment='매수보류',entry_reason='손절 거리'),
        dict(ticker='ok',score=60,return_5d_pct=2,return_20d_pct=6,volatility_annual=.2,entry_judgment='분할매수',entry_reason='기존 진입 조건 충족'),
        dict(ticker='outside',score=90,return_5d_pct=8,return_20d_pct=10,volatility_annual=.3,entry_judgment='적극매수',entry_reason='기존 진입 조건 충족'),
        dict(ticker='watch',score=93,return_5d_pct=3,return_20d_pct=20,volatility_annual=.3,entry_judgment='관망',entry_reason='추가 확인'),
        dict(ticker='missing',score=96,return_5d_pct=3,return_20d_pct=20,volatility_annual=.3,entry_judgment='적극매수',entry_reason=''),
    ])

class EntryTests(unittest.TestCase):
    def test_existing_hold_not_promoted(self):
        frame=rank(sample(),'단기',entry=True)
        self.assertEqual(frame.ticker.tolist()[0],'ok')
        self.assertEqual(frame.loc[frame['진입조건충족'],'ticker'].tolist(),['ok'])
        statuses=frame.set_index('ticker')['진입상태'].to_dict()
        self.assertEqual(statuses,{'ok':'진입 조건 충족','watch':'추가 관찰 필요','outside':'추가 관찰 필요','hot':'매수보류','missing':'재검증 필요'})
    def test_no_entry_is_not_forced(self):
        frame=rank(sample().query("ticker != 'ok'"),'스윙',entry=True)
        self.assertFalse(frame['진입조건충족'].any())
    def test_missing_judgment_fails_closed(self):
        self.assertEqual(set(entry_condition(sample().drop(columns=['entry_judgment']))),{'재검증 필요'})
    def test_baseline_unchanged(self):
        frame=rank(sample(),'단기')
        self.assertEqual(frame.ticker.iloc[0],'hot')
        self.assertAlmostEqual(frame.ranking_score.iloc[0],.5*98+.8*4-12*.3)
    def test_exact_detail_symbol_date(self):
        row={'ticker':'005930.KS','asof_price':'2026-12-17','close':179000.0}
        report={'조회 티커':'005930.KS','기준일':'2026-12-17','기준 종가':179000.0}
        self.assertTrue(detail_alignment(row,report)[0])
        self.assertFalse(detail_alignment(row,{**report,'조회 티커':'005930.KQ'})[0])
        self.assertFalse(detail_alignment(row,{**report,'기준일':'2026-12-16'})[0])
        self.assertFalse(detail_alignment(row,{**report,'기준일':None})[0])
        self.assertFalse(detail_alignment(row,{**report,'기준 종가':float('nan')})[0])
        ok,msg=detail_alignment(row,{**report,'기준 종가':174000.0})
        self.assertTrue(ok)
        self.assertIn('179,000.0000',msg)
        self.assertIn('174,000.0000',msg)

class SelectedDetailUITests(unittest.TestCase):
    def test_new_candidate_generation_invalidate_detail_cache(self):
        import ast
        from pathlib import Path
        source=Path('qp_home_r12.py').read_text(encoding='utf-8')
        node=next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.If) and ast.unparse(n.test)=="submitted or expired")
        class Fake:
            session_state={'qp_market_refresh_token':'previous','qp_live_candidates':'previous'}
        now=pd.Timestamp('2026-12-18T00:03:00Z')
        scope=dict(st=Fake(),now=now)
        exec(compile(ast.Module(body=node.body[:3],type_ignores=[]),'qp_generation','exec'),scope)
        self.assertEqual(scope['refresh_token'],now.isoformat())
        self.assertEqual(Fake.session_state['qp_market_refresh_token'],now.isoformat())
        self.assertNotIn('qp_live_candidates',Fake.session_state)

    def test_clicked_snapshot_retains_hold_before_recalculation(self):
        import ast
        from pathlib import Path
        from contextlib import nullcontext
        import numpy as np
        source=Path('qp_home_r12.py').read_text(encoding='utf-8')
        node=next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.If) and ast.unparse(n.test)=="selected and selected in set(top.ticker.astype(str))")
        events=[]
        class Fake:
            def __getattr__(self,name):
                if name=='columns':
                    return lambda n:[self]*n
                if name=='expander':
                    return lambda *a,**k:nullcontext(self)
                return lambda *args,**kw:events.append((name,*args))
        top=pd.DataFrame([{'ticker':'277410.KQ','name':'인산가','entry_reason':'RSI 75 이상; 예상 손절 거리 10% 초과','entry_risk_pct':25.0,'entry_rr':0.1,'asof_price':'2026-12-17','close':7150.0,'업데이트 시각 (KST)':'2026-12-18 09:00'}])
        table=pd.DataFrame([{'가격 기준일':'2026-12-17','검증 일봉 가격':7150.0,'통화':'KRW','추천점수':64.30,'기술점수':87,'매수판단':'매수보류'}])
        def technical(*args):
            events.append(('technical',))
            return {'조회 티커':'277410.KQ','기준일':'2026-12-17','기준 종가':7150.0,'종합 의견':'매수 조건 우세 (추격 매수 주의)','종합 점수(100)':80,'1차 매수 관찰가':5863.25,'1차 목표 관찰가':7473.57,'손실 제한 참고가':4318.21}
        scope=dict(st=Fake(),pd=pd,top=top,table=table,selected='277410.KQ',research_mode=False,technical=technical,latest_completed_session=lambda *a:None,refresh_token='test',detail_alignment=detail_alignment,strategy_rows=lambda *a:[],detail_html=lambda *a:'',chart_url=lambda *a:'',fetch_news=lambda *a,**k:([],None),ticker_query=lambda *a:'')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'qp_home_r12_selected','exec'),scope)
        before=events[:events.index(('technical',))]
        self.assertTrue(any(e[0]=='write' and '64.3' in e[1] and '87' in e[1] and '매수보류' in e[1] for e in before))
        self.assertTrue(any(e[0]=='caption' and 'RSI 75 이상' in e[1] for e in before))
        self.assertTrue(any(e[0]=='warning' and '판정을 해제하지' in e[1] for e in before))
        self.assertTrue(any(e[0]=='markdown' and '별도 기술평가 의견' in e[1] and '80/100' in e[1] for e in events))



class FlatPriceTests(unittest.TestCase):
    def test_zero_volume_with_price_adjustment(self):
        from qp_rank_r26 import option_rank
        base=dict(market='KOSDAQ',asset_type='STOCK',score=48,volatility_annual=.0062,
                  return_5d_pct=0,return_20d_pct=0,close=8200.4189)
        f=pd.DataFrame([dict(base,ticker='quiet',volume_positive_bars_20=0),
                        dict(base,ticker='active',volume_positive_bars_20=19),
                        dict(base,ticker='legacy'),
                        dict(base,ticker='ETF',asset_type='ETF',volume_positive_bars_20=0)])
        v=option_rank(f,'스윙','낮은 변동성순')
        self.assertEqual(v.attrs['inactive_count'],1)
        self.assertEqual(set(v.ticker),{'active','legacy','ETF'})
        self.assertEqual(len(option_rank(f,'스윙','종합점수순')),4)

    def test_flat_unverified_only(self):
        from qp_rank_r26 import option_rank, refresh_priority
        mode='낮은 변동성순'
        base=dict(market='KOSPI',asset_type='STOCK',score=28,volatility_annual=0,
                  return_5d_pct=0,return_20d_pct=0,close=3925)
        f=pd.DataFrame([dict(base,ticker='flat'+str(i)) for i in range(19)]+[
            dict(base,ticker='checked',entry_judgment='관망',entry_reason='회복 확인'),
            dict(base,ticker='moving',return_5d_pct=1),
            dict(base,ticker='normal',volatility_annual=.0237),
            dict(base,ticker='fund',asset_type='ETF'),
            dict(base,ticker='us',market='NASDAQ')])
        original=f.copy()
        for period in ('단기','스윙','중기','장기'):
            result=option_rank(f,period,mode)
            self.assertEqual(result.attrs['flat_unverified_count'],19)
            self.assertEqual(set(result.ticker),{'normal','checked','moving','fund','us'})
            self.assertAlmostEqual(result.iloc[-1].ranking_score,2.37)
            self.assertEqual(len(option_rank(f.iloc[:19],period,mode)),0)
            self.assertEqual(len(option_rank(f,period,'종합점수순')),len(f))
            self.assertEqual(set(refresh_priority(f,period,mode).ticker),set(f.ticker))
        pd.testing.assert_frame_equal(f,original)

if __name__=='__main__':
    unittest.main()
