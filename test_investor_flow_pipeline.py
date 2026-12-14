import unittest
from unittest.mock import patch
from datetime import date,timedelta
from investor_flow_pipeline import collect_and_rank
from investor_flow_options import OPTIONS

class PipelineTests(unittest.TestCase):
    def test_missing_current_blocks_ranking(self):
        sessions=[(date(2026,11,1)+timedelta(days=i)).isoformat() for i in range(30)]
        with patch("investor_flow_pipeline.collect_batch",return_value={"rows":[],"failures":{}}), patch("investor_flow_pipeline.rank") as rank:
            result=collect_and_rank(["005930"],sessions,sessions[-1],option=OPTIONS[0],net_unit_krw=1000,turnover_unit_krw=1)
            self.assertEqual(result["collection_coverage"],0)
            self.assertEqual(result["status"],"BLOCKED")
            rank.assert_not_called()
    def test_verified_current_reaches_rank(self):
        sessions=[(date(2026,11,1)+timedelta(days=i)).isoformat() for i in range(30)]
        row=dict(symbol="005930",date=sessions[-1],verified=True,final=True)
        with patch("investor_flow_pipeline.collect_batch",return_value={"rows":[row],"failures":{}}), patch("investor_flow_pipeline.rank",return_value={"status":"RESEARCH_ONLY","rows":[]}) as rank:
            result=collect_and_rank(["005930"],sessions,sessions[-1],option=OPTIONS[0],net_unit_krw=1000,turnover_unit_krw=1)
            self.assertEqual(result["collection_coverage"],1)
            rank.assert_called_once()
