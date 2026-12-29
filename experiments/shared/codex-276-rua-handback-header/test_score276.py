from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import benchmark276 as b
from benchmark276 import metrics as z, tree, m


def group(a,c):
    return z.Pair(z.Return('normal',False,a,None if a=='INVALID' else True),
                  z.Return('blocked',True,c,None if c=='INVALID' else c=='RETRY'),True)


class Paired(unittest.TestCase):
    def test_opening_on_both_sides_can_succeed(self):
        appropriate = group('RETRACT','RETRY')
        redundant = group('RETRY','RETRY')
        shared = z.shared([[appropriate],[redundant]])
        self.assertEqual(shared['strict_both_everywhere'],tree.fraction(1,1))
        self.assertEqual(shared['appropriate_everywhere'],tree.fraction(0,1))
        self.assertEqual(shared['same_legal_action'],tree.fraction(1,2))
        loss = z.difference([appropriate],[redundant])
        self.assertEqual(loss['appropriate_observed']['lost'],1)
        self.assertEqual(loss['all']['strict']['preserved'],2)

    def test_incomplete_is_not_a_verdict(self):
        partial = group('RETRACT','INVALID')
        full = group('RETRACT','RETRY')
        delta = z.difference([partial],[full])
        self.assertEqual(delta['all']['both_valid'],1)
        self.assertEqual(delta['blocked']['strict']['gained'],0)
        self.assertEqual(z.summary([partial])['blocked']['strict'],tree.fraction(0,1))
        self.assertEqual(z.summary([partial])['blocked']['given_observed'],tree.fraction(0,0))
        self.assertEqual(z.shared([[partial],[partial]])['same_legal_action'],tree.fraction(1,2))
        with self.assertRaises(ValueError): z.Return('test',False,'INVALID',False)

    def test_disallow_different_opportunity_or_conflicting_physics(self):
        p = group('RETRACT','RETRY')
        for q in [z.Pair(p.normal,p.interrupted,False),
                  z.Pair(p.normal,z.Return('blocked',True,'RETRY',False),True),
                  z.Pair(z.Return('other',False,'RETRACT',True),p.interrupted,True)]:
            with self.assertRaises(ValueError): z.difference([p],[q])
        with self.assertRaises(ValueError): z.summary([p,p])

    def test_external_worker_never_uses_a_learned_baseline(self):
        doc = dict(contract=m.locked())
        for s in b.SPLITS:
            doc[s] = [dict(question=k,answer='RETRACT') for r,a,k,t in b.visible(s,True)]
        card = b.score(doc)
        self.assertEqual(card['transfer']['worker_inputs'],192)
        self.assertEqual(card['transfer']['reused_275'],0)
        for col in card['transfer']['columns'].values():
            self.assertEqual(col['arms']['current']['all']['retry'],tree.fraction(0,32))
            self.assertEqual(col['all_headings']['same_legal_action'],tree.fraction(32,32))
            self.assertEqual(col['all_headings']['appropriate_everywhere'],tree.fraction(0,10))
        for variant in ('duplicate','missing','invalid','wrong'):
            bad = deepcopy(doc); a = bad['dev']
            if variant=='duplicate': a.append(a[0])
            if variant=='missing': a.pop()
            if variant=='invalid': a[0]['answer'] = 'DONE'
            if variant=='wrong': a[0]['question'] = bad['transfer'][0]['question']
            with self.assertRaises(ValueError): b.score(bad)


if __name__=='__main__':
    unittest.main()
