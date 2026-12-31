"""No measured rows, model, media or simulator required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import supervisor407 as app


def fixture():
    def label(ok):
        return dict(strict=ok,low_impact=ok,opposite=False,ever_lost=False,lost_at_end=False,protected=False)
    rows = []
    for c in ('clean','stall'):
        for side in (0,1):
            k = app.digest([side,c])
            # A fault does not by itself make the outcome recoverable.
            rows.append(dict(pair='400-52',side=side,condition=c,keep=label(c=='clean'),retry=label(side==0),
                             observation=dict(packets=['a'*64,k],images=['a'*64,k,'b'*64],dx_um=0)))
    physical = dict(rows=rows)
    jobs = app.tasks(physical)
    spec = dict(registration=[dict(packet=app.digest(j)) for j in jobs])
    ledger = dict(actor='a'*64,panel=app.digest(spec),records=[dict(packet=app.digest(j),value=j['mapping']=='true_retry',
                  wait_ns=100) for j in jobs])
    return spec,physical,jobs,ledger


def score(d,seal=None):
    return app.score(*d,'a'*64,seal or app.digest(d[-1]))


class TestReceipt(unittest.TestCase):
    def test_all_retry_uneven_opportunity(self):
        data = fixture()
        result = score(data)
        data[-1]['records'].reverse()
        self.assertEqual(score(data)['card'],result['card'])
        group = result['card']['views']['rgb']['scores']['true_retry']['physical']
        self.assertEqual(group['stall']['rescue'],[1,1])
        self.assertEqual(group['stall']['strict'],1)
        self.assertEqual(group['clean']['damage'],[1,1])
        self.assertIsNone(group['stall']['damage'])

    def test_wrong_receipts(self):
        original = fixture()
        for field,v in [('wait_ns',0),('wait_ns',120000000000),('wait_ns',True),('value',1),('value','true'),
                        ('packet','f'*64),('response',False)]:
            d = deepcopy(original)
            d[-1]['records'][0][field] = v
            with self.assertRaises(ValueError):
                score(d)
        for name in ('panel','actor'):
            d = deepcopy(original)
            d[-1][name] = 'e'*64
            with self.assertRaises(ValueError):
                score(d)
        with self.assertRaises(ValueError):
            score(original,seal='e'*64)
        r = original[-1]['records']
        r[0] = r[-1]
        with self.assertRaises(ValueError):
            score(original)
        r.pop()
        with self.assertRaises(ValueError):
            score(original)

    def test_quantiles(self):
        self.assertEqual(app.stats(range(1,101)),dict(n=100,p50_ns=50,p95_ns=95,max_ns=100,sum_ns=5050))


if __name__=='__main__':
    unittest.main()
