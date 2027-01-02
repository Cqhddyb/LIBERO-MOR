"""Scoring checks use synthetic answers, not results from an incomplete session."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fit481
import score481 as s
from score481 import digest


def examples():
    def point(i,j,l):
        return dict(start=i,role=j,lost=l,progress=dict(reached=l==2,um=67000 if l==2 else 40000),
                    physical_difference=True,
                    branches=[dict(strict=k,tolerant=True,nominal20=True) for k in (l==2,l!=2)])
    return [point(i,j,l) for i in (1,6,8,15) for j in range(4) for l in (2,9)]


def replies(f):
    return {(k,v):dict(value=f(k,v),ns=5000,wait_ns=350_000_000+int(v)) for k in range(32) for v in (True,False)}


class Counts(unittest.TestCase):
    def test_opposite_actions_same_average(self):
        points = examples()
        out = s.sensitivity(points,dict(fresh=[False]*32,old=[True]*32))
        self.assertEqual(out['old_vs_fresh']['strict'],dict(n=32,lost=16,gained=16,both=0,neither=0))
        self.assertEqual(out['fresh']['strict']['hits'],out['old']['strict']['hits'])
        self.assertEqual(out['old']['strict']['rescue'],16)
        self.assertEqual(out['old']['strict']['harm'],16)
        self.assertEqual(out['old']['nominal20']['hits'],32)
        self.assertEqual(out['old_vs_fresh']['tolerant']['lost'],0)

    def test_noninformative_branches(self):
        points = examples()
        for p in points:
            for b in p['branches']:
                b['strict'] = False
        a = s.counts(points,[True]*32)
        for k in ('hits','rescue','harm','at_risk','could_rescue'):
            self.assertEqual(a['strict'][k],0)
        self.assertEqual(a['tolerant']['hits'],32)

    def test_matching_and_deadline(self):
        a = replies(lambda k,v:v==(k%2==0))
        b = replies(lambda k,v:True)
        out = s.evaluate(examples(),dict(fresh=a,old=b))
        self.assertEqual(out['by_view']['old']['consistent_actions'],0)
        self.assertEqual(out['by_view']['fresh']['starts_all'],4)
        self.assertEqual(out['by_view']['old']['within_350ms'],32)
        self.assertEqual(out['less_than']['fresh']['strict']['requests_both'],16)
        self.assertEqual(out['less_than']['old_vs_fresh']['strict']['lost'],16)
        self.assertEqual(out['at_least']['old']['patches'],0)
        b[1,True]['value'] = 1
        with self.assertRaises(ValueError):
            s.evaluate(examples(),dict(fresh=a,old=b))

    def test_calibration_does_not_peek_at_holdout_or_old(self):
        rows = [dict(start=p['start'],fresh=2 if p['progress']['reached'] else 1,
                     old=40000,reached=p['progress']['reached']) for p in examples()]
        check = fit481.fit(rows,1)
        self.assertEqual(check['cut'],1)
        self.assertEqual(check['train'],[6,8,15])
        for row in rows:
            row['old'] = 0
            if row['start']==1:
                row['fresh'] = 190
                row['reached'] = not row['reached']
        self.assertEqual(fit481.fit(rows,1),check)
        for row in rows:
            row['fresh'] = 1 if row['reached'] else 3
        inv = fit481.fit(rows,1)
        self.assertFalse(inv['ordered'])
        self.assertEqual(inv['cut'],2)

    def test_input_and_rounding(self):
        refs = [['a','b'],['a','a']]
        original = {digest(pair):dict(frames=pair,absolute=fit481.rgb.SIZE if i==0 else 0,
                                      value=1000 if i==0 else 0) for i,pair in enumerate(refs)}
        fit481.validate(refs,original)
        for k,v in [('absolute',1),('value',True),('frames',['b','a'])]:
            x = copy.deepcopy(original)
            x[digest(refs[1])][k] = v
            with self.assertRaises(ValueError):
                fit481.validate(refs,x)
        original.pop(digest(refs[0]))
        with self.assertRaises(ValueError):
            fit481.validate(refs,original)

    def test_incomplete_or_aliased(self):
        with self.assertRaises(ValueError):
            s.transitions([True],[True, False])
        with self.assertRaises(ValueError):
            s.counts(examples(),[True]*31)
        with self.assertRaises(ValueError):
            s.counts(examples(),[0]*32)



    def test_external_contract(self):
        actor = digest('new test controller')
        ledger = dict(actor=actor,support=s.SUPPORT)
        for arm,folder in [('fresh',s.q.HERE),('old',s.HERE)]:
            plan = s.read(folder/'questions.json')
            ledger[arm] = dict(questions=digest(plan), answers=[
                dict(header=r['header'],packet=r['packet'],value=True,ns=5,wait_ns=10)
                for r in plan['registration']])
        out = s.external(ledger,actor,digest(ledger))
        self.assertIsNone(out['online_score'])
        self.assertEqual(out['model']['by_view']['old']['consistent_actions'],0)
        with self.assertRaises(ValueError):
            s.external(ledger,actor,'f'*64)
        ledger['old']['answers'].reverse()
        with self.assertRaises(ValueError):
            s.external(ledger,actor,digest(ledger))

if __name__=='__main__':
    unittest.main()
