from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit291 import chain,api
from recount291 import check
from test_feedback290 import fixture,answers


class TestChain(unittest.TestCase):
    def setUp(self):
        self.meta = {(s,g):('pair',str(s)) for s in range(4) for g in api.GOALS}
        self.traces = {(*k,g):(('ready',True,'continue') if g==k[1] else ('wrong_bin',False,'misplaced'))
                       for k in self.meta for g in api.GOALS}
        self.choices = {k:k[1] for k in self.meta}

    def test_coverage(self):
        out,_ = chain.measure(self.meta,self.choices,self.traces)
        self.assertEqual(out['coverage']['both_goals_all_four'],1)
        self.assertEqual(out['joint'],8)
        self.assertEqual(out['selected_branch']['strict_continue'],8)

    def test_different_items(self):
        for key in self.meta:
            if key[0]<2:
                self.choices[key] = 'ap-bp'
            else:
                self.traces[(*key,key[1])] = ('ready',True,'review')
        out,_ = chain.measure(self.meta,self.choices,self.traces)
        self.assertEqual((out['paired'],out['selected'],out['joint']),(4,4,0))
        self.assertEqual(out['selected_branch']['unobserved_shared'],4)
        self.assertEqual(out['selected_branch']['strict_interrupt'],4)

    def test_bad_route(self):
        self.choices[0,'ar-bp']='ap-br'
        self.choices[1,'ar-bp']='INVALID'
        out,_ = chain.measure(self.meta,self.choices,self.traces)
        self.assertEqual(out['selected_branch']['other_split_reported'],1)
        self.assertEqual(out['selected_branch']['no_dispatch'],1)
        self.assertEqual(out['coverage']['both_goals_all_four'],0)
        self.assertEqual(out['both_goals'],2)

    def test_missing(self):
        self.traces.popitem()
        with self.assertRaises(ValueError):
            chain.measure(self.meta,self.choices,self.traces)

    def test_recount(self):
        items = fixture()
        first = {}
        for r,_,_ in items:
            r.update(order=[1,-1],scene='two-bins--test--pair',room='test')
            for menu in api.MENUS:
                q = api.v.question(api.v.text(r['instruction'],menu),r['rgb'][1])
                first[q] = ('C' if r['goal']=='ap-br' else 'B') if menu=='forward' else 'B'
        second = answers(items)
        out = chain.join(items,first,second)
        def log(choices):
            return dict(calls=[dict(question=k,logits=[float(c==x) for x in 'ABCD']) for k,c in choices.items()])
        self.assertEqual(out['fresh']['forward']['joint'],2)
        self.assertEqual(out['fresh']['reversed']['joint'],1)
        check(items,log(first),log(second),out)
        out['fresh']['forward']['joint']=1
        with self.assertRaises(ValueError):
            check(items,log(first),log(second),out)
