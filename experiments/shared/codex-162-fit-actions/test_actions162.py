from copy import deepcopy
import unittest

import numpy as np

import design162 as d
from design162 import score, c, p


def demo():
    x = np.zeros((234,7),dtype=np.float64)
    x[:,6] = -1
    x[64:186,6] = 1
    return x


def fake(h,ref=None):
    plan = d.plan(h,ref is None)
    rows = [dict(index=i,observed=d.digest(i),noise=d.digest('noise'),proposed=d.digest((h,i)),
                 calls=24,valid=234,score=score.measure(demo(),demo(),d.PHASES)) for i in plan['ids']]
    return dict(plan=plan,pilot=ref,rows=rows)


class TestActions(unittest.TestCase):
    def test_exact(self):
        s = score.measure(demo(),demo(),d.PHASES)
        d.check_result(s)
        self.assertEqual(s['edges'],[dict(offset=i,direction=t,before=4,after=4) for i,t in d.EDGES])
        self.assertEqual(score.summarize([s],c.PHASES)['sign_ok'],234)

    def test_stuck_closed(self):
        x=demo(); x[:,6]=2.
        s=score.measure(demo(),x,d.PHASES)
        d.check_result(s)
        self.assertEqual([s['edges'][0]['before'],s['edges'][1]['after']],[0,0])
        a=score.summarize([s],c.PHASES)
        self.assertEqual((a['sign_ok'],a['close'],a['clipped'][6]),(122,234,234))

    def test_nonfinite_and_shape(self):
        for bad in (demo()[:-1],demo().astype(int),np.full((234,7),np.nan)):
            with self.assertRaises(ValueError):
                score.measure(demo(),bad,d.PHASES)
        with self.assertRaises(ValueError):
            score.measure(demo(),demo(),d.PHASES,70)

    def test_boundary_error(self):
        x=demo();x[64,6]=0.;x[185,6]=-1.
        s=score.measure(demo(),x,d.PHASES)
        d.check_result(s)
        self.assertEqual([s['edges'][0]['after'],s['edges'][1]['before']],[3,3])
        s['edges'][0]['after']=4
        s['phases']['close']['close']=0
        with self.assertRaises(ValueError):
            d.check_result(s)

    def test_bad_total(self):
        s=score.measure(demo(),demo(),d.PHASES)
        s['phases']['approach']['abs_error'][0]=float('nan')
        with self.assertRaises(ValueError):
            d.check_result(s)
        s=score.measure(demo(),demo(),d.PHASES)
        s['edges'][1]['before']=3
        with self.assertRaises(ValueError):
            d.check_result(s)

    def test_scope(self):
        self.assertEqual([i for t in d.STARTS for i in range(t,min(t+10,235))],list(range(1,235)))
        self.assertEqual([sum(i in d.ids(h) for h in d.MODELS) for i in range(12)],[3]*12)
        with self.assertRaises(ValueError):
            d.ids(False)

    def test_assignment_and_noise(self):
        pilots=[fake(h) for h in d.MODELS]
        rest=[fake(h,d.digest(pilots)) for h in d.MODELS]
        self.assertEqual(len(d.join(pilots,rest)),36)
        for key,value in [('noise',d.digest('other')),('observed',d.digest('changed')),('index',0),('valid',240)]:
            bad=deepcopy(rest);bad[0]['rows'][0][key]=value
            with self.assertRaises(ValueError):
                d.join(pilots,bad)
        with self.assertRaises(ValueError):
            d.join(pilots,list(reversed(rest)))
        with self.assertRaises(ValueError):
            d.join(pilots,rest[:-1])
