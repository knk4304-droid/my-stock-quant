import ast
import inspect
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from qp_adaptive_observation_r27 import (ADAPTIVE_RESEARCH_ENABLED, PERIODS, research_plan,
                                         product_type_from_catalog, render_research)
from technical_report_v63 import analyze_history, get_technical_report

def sample():
    idx=pd.bdate_range('2026-09-01',periods=65)
    c=np.r_[np.linspace(100,109,45),np.linspace(109.5,110,20)]
    d=pd.DataFrame(dict(High=c+.3,Low=c-.3,Close=c,Volume=np.repeat(1000,65)),index=idx)
    d.loc[idx[-20],'High']=118
    return d

class ResearchTests(unittest.TestCase):
    def test_all_periods_and_cost_check(self):
        plans=[research_plan(sample(),p,product_type='stock') for p in PERIODS]
        self.assertTrue(all(x['status']=='research_only' for x in plans))
        self.assertEqual([x['hold_sessions'] for x in plans],[3,10,60])
        self.assertEqual(len({x['zone1'] for x in plans}),3)
        self.assertEqual(len({x['stop'] for x in plans}),3)
        for x in plans:
            self.assertLess(x['stop'],x['zone2'][0])
            self.assertLess(x['zone2'][1],x['zone1'][0])
            self.assertLessEqual(x['zone1'][1],x['close'])
            self.assertGreater(x['target1'],x['close'])
            self.assertGreaterEqual(x['rr_net'],1.5)
            self.assertLessEqual(x['stop_distance_pct'],10+1e-10)
            self.assertIsNone(x['current_price'])
            self.assertAlmostEqual(x['rr_net'],(x['target1']-x['zone1'][1]-.005*x['zone1'][1])/(x['zone1'][1]-x['stop']+.005*x['zone1'][1]))
        self.assertEqual(research_plan(sample(),'스윙',product_type='stock',roundtrip_bps=900)['status'],'unavailable')

    def test_invalid_stale_and_incomplete(self):
        frame=sample()
        self.assertEqual(research_plan(frame.iloc[:-1],'단기',product_type='stock')['status'],'unavailable')
        self.assertEqual(research_plan(frame,'단기',product_type='stock',expected_session='2026-12-01')['status'],'unavailable')
        for f in (pd.concat([frame,frame.tail(1)]),frame.iloc[::-1],frame.assign(Volume=np.nan),frame.assign(High=0),frame.assign(Volume=0)):
            self.assertEqual(research_plan(f,'단기',product_type='stock')['status'],'unavailable')
        self.assertEqual(research_plan(frame,'단기',product_type='stock',roundtrip_bps=-1)['status'],'unavailable')

    def test_regimes_and_fail_closed(self):
        d=sample(); a=d.copy(); a['Close']=np.linspace(130,100,65); a['High']=a.Close+.3;a['Low']=a.Close-.3
        self.assertEqual(research_plan(a,'스윙',product_type='stock')['regime'],'하락 추세')
        b=d.copy(); b['High']=b.Close*1.1;b['Low']=b.Close*.9
        self.assertEqual(research_plan(b,'스윙',product_type='stock')['regime'],'고변동')
        for f in (a,b):
            plan=research_plan(f,'스윙',product_type='stock')
            self.assertIsNone(plan['zone1']);self.assertIsNone(plan['stop'])
        c=d.copy();c.iloc[-1,c.columns.get_loc('Close')]=120;c.iloc[-1,c.columns.get_loc('High')]=120.3
        self.assertEqual(research_plan(c,'단기',product_type='stock')['regime'],'저항 돌파')
        self.assertEqual(research_plan(d,'단기',product_type='stock')['regime'],'상승 후 눌림목')

    def test_products_and_unavailable_inputs(self):
        self.assertEqual(research_plan(sample(),'중기',product_type='etf')['status'],'research_only')
        for typ in ('leveraged_etf','inverse_etf','unknown'):
            self.assertIsNone(research_plan(sample(),'단기',product_type=typ)['zone1'])
        catalog=pd.DataFrame({'ticker':['A','B','C','D'],'asset_type':['STOCK','ETF','ETF','ETF'],'name':['Company','KODEX 200','KODEX 인버스','KODEX 레버리지']})
        self.assertEqual([product_type_from_catalog(catalog,t) for t in ('A','B','C','D','X')],['stock','unknown','inverse_etf','leveraged_etf','unknown'])

    def test_legacy_unchanged_and_default_off(self):
        self.assertFalse(ADAPTIVE_RESEARCH_ENABLED)
        self.assertIsNone(inspect.signature(get_technical_report).parameters['adaptive_product_type'].default)
        d=sample();r=analyze_history(d)
        atr=r['ATR(14)'];c=r['기준 종가'];ma=r['20일선'];support=r['최근 20일 지지 후보'];res=r['최근 20일 저항 후보']
        self.assertAlmostEqual(r['1차 매수 관찰가'],round(min(ma,c-.5*atr),2))
        self.assertEqual(r['1차 목표 관찰가'],round(max(res,c+atr),2))
        self.assertNotIn('적응형 관찰 연구',r)
        home=Path('qp_home_r12.py').read_text(encoding='utf-8')
        self.assertEqual(len([n for n in ast.walk(ast.parse(home)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='render_research']),2)
        self.assertIn('if ADAPTIVE_RESEARCH_ENABLED:',home)

    def test_renderer_original_hold_and_no_levels(self):
        events=[]
        class Fake:
            def __getattr__(self,k): return lambda value:events.append((k,value))
        plans={p:research_plan(sample(),p,product_type='stock') for p in PERIODS}
        render_research(Fake(),{'적응형 관찰 연구':plans},period='단기',original_judgment='매수보류')
        text=' '.join(str(x[1]) for x in events)
        self.assertIn('기존 판정: 매수보류',text);self.assertIn('운영 판단 미반영',text)
        self.assertIn('109.76 ~ 109.94',text);self.assertNotIn('스윙 ·',text)
        events.clear()
        render_research(Fake(),{'적응형 관찰 연구':{'단기':research_plan(sample(),'단기',product_type='unknown')}})
        self.assertFalse(any(k=='write' for k,_ in events))

if __name__=='__main__':unittest.main()
