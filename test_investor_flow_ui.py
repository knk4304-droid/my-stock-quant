import unittest
from unittest.mock import patch
from investor_flow_ui import choose_symbols, query_flow, config, FLOW_MODES, show
from qp_strategy_menu import ordered_modes
from datetime import date,timedelta
class Tests(unittest.TestCase):
    def setUp(self):
        self.days=[str(date(2026,10,1)+timedelta(days=i)) for i in range(40)]
        self.settings={'net_unit_krw':1,'turnover_unit_krw':1}
    def test_menu_reachable_all_six(self):
        for period in ['단기','스윙','중기']:
            self.assertTrue(set(FLOW_MODES).issubset(ordered_modes(period)))
    def test_unconfigured_does_not_call(self):
        with patch.dict('os.environ',{},clear=True):
            self.assertIsNone(config())
            with patch('investor_flow_pipeline.collect_and_rank') as c:
                self.assertEqual(query_flow(['005930.KS'],self.days,self.days[-1],FLOW_MODES[0],'단기')['status'],'BLOCKED')
                c.assert_not_called()
    def test_sample_bounded(self):
        symbols,total=choose_symbols([f'{i:06d}.KS' for i in range(200)]+['AAPL','005001.KQ'],'2026-12-23')
        self.assertEqual(len(symbols),100)
        self.assertEqual(total,201)
    def test_valid_actual_flow_rank(self):
        # Run real ranking on a synthetic provider payload; no claim of actual market data.
        from investor_flow_options import rank
        def collector(symbols,sessions,expected,option,period,**settings):
            rows=[dict(symbol=s,market='KR',date=d,verified=True,final=True,foreign_net_krw=i*i,institution_net_krw=5 if s!='000002' else -5,turnover_krw=10000) for i,d in enumerate(sessions) for s in symbols]
            return {**rank(rows,sessions,expected,symbols,option,period=period),'collection_coverage':1}
        for opt in FLOW_MODES[-2:]:
            ans=query_flow(['000001.KS','000002.KS'],self.days,self.days[-1],opt,'단기',settings=self.settings,collector=collector)
            self.assertEqual(ans['status'],'RESEARCH_ONLY')
            self.assertEqual([r['symbol'] for r in ans['rows']],['000001'])
    def test_no_stale_or_partial_result(self):
        for payload in [{'status':'RESEARCH_ONLY','as_of':'stale','coverage':1,'collection_coverage':1,'rows':[{'symbol':'005930'}]},
                        {'status':'RESEARCH_ONLY','as_of':self.days[-1],'coverage':.7,'collection_coverage':1,'rows':[{'symbol':'005930'}]}]:
            ans=query_flow(['005930.KS'],self.days,self.days[-1],FLOW_MODES[0],'단기',settings=self.settings,collector=lambda *a,**k:payload)
            self.assertEqual(ans['rows'],[])
    def test_ui_warning(self):
        from unittest.mock import Mock
        st=Mock()
        with patch.dict('os.environ',{},clear=True):
            show(st,[],self.days[-1],self.days,FLOW_MODES[0],'단기','한국 주식')
            self.assertIn('수급 미확보/검증 전',st.warning.call_args.args[0])
            st.dataframe.assert_not_called()

    def test_mode_labels_research_not_recommendation(self):
        from qp_strategy_menu import mode_label
        for mode in ('추세·위험균형순','반등유망순','눌림목매수유망순','추세돌파유망순'):
            self.assertIn('성과 미검증',mode_label(mode))
        self.assertIn('진입조건 우선',mode_label('현재매수유망순'))
    def test_score_pair_diagnostics(self):
        from qp_score_diagnostics import describe
        import pandas as pd
        result=describe(pd.DataFrame({'score':[87,87,70,None],'continuous_score_challenger':[80,81,None,100]}))
        self.assertEqual(result['unique'],2)
        self.assertEqual(result['mode_count'],2)
        self.assertEqual(result['paired']['baseline_unique'],1)
        self.assertEqual(result['paired']['challenger_unique'],2)
