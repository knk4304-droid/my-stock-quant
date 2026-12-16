"""Verify the actual dashboard macro path calls its validated quote adapter."""
import ast
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import qp_index_live

class MacroScreenTest(unittest.TestCase):
    def test_macro_gate_and_independent_failure(self):
        tree=ast.parse(Path(__file__).with_name('app.py').read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='fetch_realtime_macro')
        module=ast.Module(body=[node],type_ignores=[])
        yf,requests=Mock(),Mock()
        globals_={'yf':yf,'requests':requests,'fetch_usdkrw':lambda *args:{'val':1300,'change':0,'asof':'test'}}
        exec(compile(module,'app.py','exec'),globals_)
        def quote(symbol,fetch,naver):
            if symbol=='^KS11': raise ValueError('stale session')
            return 1234.,1.,'2026-12-16','최근 확정 일봉'
        with patch.object(qp_index_live,'quote_with_fallback',side_effect=quote) as provider:
            result=globals_['fetch_realtime_macro']()
        self.assertEqual(provider.call_count,5)
        self.assertIsNone(result['KOSPI']['val'])
        self.assertIn('stale session',result['KOSPI']['error'])
        self.assertEqual(result['KOSDAQ']['val'],1234.)
        self.assertEqual(result['NASDAQ']['asof'],'2026-12-16')
        self.assertIn('검증 미완료',result['USDKRW']['basis'])
