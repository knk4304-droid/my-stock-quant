import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import forward_validation_v95 as fv


class ForwardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / 'recommendation_history.csv'
        self.base = dict(ticker='005930.KS', entry_date='2026-12-24', entry_close='100.0000',
                         recorded_at_utc='2026-12-24T08:00:00Z', name='NA', period='단기')
        self.now = pd.Timestamp('2027-02-01')
        self.days = fv.sessions('XKRX', pd.Timestamp('2026-12-24'))
        self.bars = pd.DataFrame({'Close':range(100,121),'Volume':1000},
                                 index=pd.DatetimeIndex(self.days).tz_localize('Asia/Seoul'))

    def exercise(self, rows, bars):
        pd.DataFrame(rows).to_csv(self.path, encoding='utf-8-sig', index=False)
        original = self.path.read_bytes()
        with patch.object(fv,'DATA',self.root), patch('yfinance.Ticker') as api, \
                patch.object(fv,'_today',return_value=self.now):
            api.return_value.history.return_value=bars
            fv.update_forward_returns(40)
        self.assertLessEqual(api.call_count,1)
        if api.called:
            self.assertTrue(api.return_value.history.call_args.kwargs['auto_adjust'])
        return original

    def test_immutable_and_calendar(self):
        rows=[self.base,dict(self.base,period='스윙',close_1d='101.0000',date_1d='2026-12-28',return_1d_pct='1.00')]
        self.exercise(rows,self.bars)
        d=pd.read_csv(self.path,dtype=str,keep_default_na=False)
        for i,row in enumerate(rows):
            for k,v in row.items():
                self.assertEqual(d.at[i,k],v)
        self.assertEqual(d.at[0,'date_1d'],'2026-12-28')
        self.assertEqual(d.at[0,'return_20d_pct'],'20.0')
        self.assertEqual(d.at[1,'return_5d_pct'],'5.0')

    def test_reject_mixed_basis_zero_and_duplicates(self):
        for bars in [self.bars.assign(Close=self.bars.Close-.1),
                     self.bars.assign(Volume=0), self.bars.assign(Close=float('inf')),
                     pd.concat([self.bars,self.bars.iloc[:1]]), self.bars.iloc[1:]]:
            self.assertEqual(self.exercise([self.base],bars),self.path.read_bytes())

    def test_never_shift_missing_session(self):
        self.exercise([self.base],self.bars.drop(self.bars.index[3]))
        d=pd.read_csv(self.path)
        self.assertEqual(d.at[0,'return_1d_pct'],1)
        self.assertTrue(pd.isna(d.at[0,'return_5d_pct']))
        self.assertTrue(pd.isna(d.at[0,'return_20d_pct']))

    def test_intraday_and_already_known_observations(self):
        self.assertEqual(self.exercise([dict(self.base,recorded_at_utc='2026-12-24T02:00Z')],self.bars),self.path.read_bytes())
        self.exercise([dict(self.base,recorded_at_utc='2026-12-28T08:00Z')],self.bars)
        d=pd.read_csv(self.path)
        self.assertTrue(pd.isna(d.at[0,'return_1d_pct']))
        self.assertEqual(d.at[0,'return_5d_pct'],5)

    def test_partial_and_immature(self):
        self.now=pd.Timestamp('2026-12-29')
        row=dict(self.base,close_1d='101.0000')
        self.assertEqual(self.exercise([row],self.bars),self.path.read_bytes())

    def test_rotation(self):
        groups={str(i):[] for i in range(93)}
        batches=[fv.query_order(groups,40,d) for d in pd.bdate_range('2026-12-24',periods=3)]
        self.assertEqual(set().union(*batches),set(groups))
        self.assertTrue(all(len(set(b))==40 for b in batches))

    def test_us_holiday(self):
        self.assertEqual(fv.sessions('XNYS',pd.Timestamp('2026-12-24'))[1],pd.Timestamp('2026-12-28'))
