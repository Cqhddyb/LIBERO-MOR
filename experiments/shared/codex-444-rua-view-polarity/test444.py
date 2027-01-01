"""Purely synthetic; deliberately contains no reference to any measured trajectory."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cross as x


def cases():
    return dict(version=x.VERSION, source=x.pin('fixture'),rows=[
        dict(start=2,role=j,keys={c:x.pin([j,c]) for c in x.CODES},strict={'HH':True,'HL':False,'LH':False,'LL':True})
        for j in range(4)])


def ledger(panel,fn):
    return {k:fn(c) for r in panel['rows'] for c,k in r['keys'].items()}


class TestCross(unittest.TestCase):
    def test_one_camera(self):
        p = cases()
        for axis, name in enumerate(('front','wrist')):
            out = x.score(p, ledger(p,lambda c:c[axis]==c[2]))
            self.assertEqual(out['coherent']['all_requests_robust_starts'],1)
            self.assertEqual(out['coherent']['correct'],16)
            self.assertEqual(out['conflicts'],dict(cells=16,follow_front=16*(1-axis),follow_wrist=16*axis))
            self.assertEqual(out['exact_patterns'],{name:4})
            self.assertEqual(out['edges'][name]['action_flips'],16)
            self.assertEqual(out['edges']['statement']['answer_flips'],16)
            self.assertEqual(out['edges']['statement']['action_flips'],0)
            self.assertEqual(out['branch_lookup']['robust_pass'],4)

    def test_constant_answer_vs_constant_action(self):
        p = cases()
        raw = x.score(p,ledger(p,lambda c:True))
        same = x.score(p,ledger(p,lambda c:c[2]=='H'))
        for v in (raw,same):
            self.assertEqual(v['coherent']['correct'],8)
            self.assertEqual(v['coherent']['all_four_correct'],0)
        self.assertEqual(raw['coherent']['action_stable'],0)
        self.assertEqual(same['coherent']['action_stable'],8)
        self.assertEqual(raw['coherent']['both_wordings_correct'],0)
        self.assertEqual(same['coherent']['both_wordings_correct'],4)

    def test_absent_opportunity_and_no_conflict_grades(self):
        p = cases()
        for row in p['rows']:
            row['strict']['HH']=False
        out = x.score(p,ledger(p,lambda c:c[0]==c[2]))
        self.assertIsNone(out['branch_lookup']['robust_pass'])
        self.assertEqual(out['branch_lookup']['strict'],8)
        self.assertEqual(set(out['rows'][0]['strict_lookup']),{'HHH','HHL','LLH','LLL'})
        self.assertEqual(out['coherent']['correct'],16)

    def test_aliases_and_incomplete(self):
        p = cases()
        p['rows'][0]['keys']['HHH'] = p['rows'][1]['keys']['HHH']
        answers = ledger(p, lambda c:False)
        self.assertEqual(x.score(p,answers)['distinct_inputs'],31)
        k = next(iter(answers))
        for bad in ({**answers,k:1}, {**answers,x.pin('new'):True}, {i:v for i,v in answers.items() if i!=k}):
            with self.assertRaises(ValueError):
                x.score(p,bad)
        for badrows in (p['rows'][:3],p['rows']+[p['rows'][0]]):
            with self.assertRaises(ValueError):
                x.score(dict(p,rows=badrows),answers)

    def test_external_commitment(self):
        p = cases()
        actor = x.pin('third party')
        doc = dict(actor=actor, panel=x.pin(p), answers=ledger(p,lambda c:c[1]==c[2]))
        seal = x.pin(doc)
        self.assertFalse(x.external(p,x.pin(p),actor,doc,seal)['certified'])
        with self.assertRaises(ValueError):
            x.external(p,x.pin(p),x.pin('other'),doc,seal)
        with self.assertRaises(ValueError):
            x.external(p,x.pin(p),actor,dict(doc,answers={}),seal)

    def test_all_256_action_patterns(self):
        p = cases()
        for pattern in range(256):
            h = dict(zip(x.CODES,[bool(pattern & (1<<n)) for n in range(8)],strict=True))
            out = x.score(p,ledger(p,lambda c:h[c]==(c[2]=='H')))
            edges = out['edges']
            for n,k in enumerate(('front','wrist','statement')):
                # Independent XOR on an integer index instead of rewriting a character.
                flips = sum(((pattern >> j) ^ (pattern >> (j ^ (4 >> n)))) & 1 for j in range(8)) // 2
                self.assertEqual(edges[k]['action_flips'],4*flips)
            self.assertEqual(out['coherent']['correct'],out['branch_lookup']['strict'])
            self.assertEqual(out['coherent']['all_four_correct'],4*int(pattern&195==3))
            self.assertEqual(out['conflicts']['follow_front']+out['conflicts']['follow_wrist'],16)


if __name__ == '__main__':
    unittest.main()
