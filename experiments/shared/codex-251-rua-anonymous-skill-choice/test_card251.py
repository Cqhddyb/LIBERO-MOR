"""Generated demonstrations, controller outcomes and scores. No real selection or physical data."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import seal251
from seal251 import api, digest, grading
sys.path.insert(0,str(seal251.e.PAST))
from test_transfer250 import example, sample


class Card(unittest.TestCase):
    def setUp(self):
        self.p, self.physical = example()
        self.room = self.p['routes'][0]
        self.source_keys = api.transfer.source_keys(self.room,0)
        self.source = {k:self.physical['outcomes'][k]['strict'] for k in self.source_keys}
        self.m, self.texts = api.schedule(self.p, digest(self.p), self.source)
        self.worker = digest('example')
        records = [dict(question=k, logits=[0.5,-1.0], local_ns=50, wait_ns=80) for k in sorted(self.texts)]
        self.evidence = dict(schema=grading.SCHEMA, schedule=digest(self.m), worker=self.worker, calls=records)

    def args(self):
        return self.m,digest(self.m),self.worker,self.evidence

    def card(self, choice=None):
        if choice is None:
            choice = grading.freeze(*self.args())
        return grading.score(self.p,digest(self.p),*self.args(),choice,digest(choice),self.physical,digest(self.physical))

    def test_first_symbol_not_same_skill(self):
        c = self.card()
        self.assertEqual(c['cost'],dict(unique=len(self.texts),local_ns=50*len(self.texts),wait_ns=80*len(self.texts)))
        self.assertLess(c['cost']['unique'], 12*6)
        for role in api.ROLES:
            b = c['paired'][role]['all']
            self.assertEqual(b,dict(n=12, stable=0, changed=12, one=2,both_right=0,both_wrong=0,
                                    left_binding_only=1,right_binding_only=1,robust_rate=0.))
            for key,fixed in zip(grading.BINDINGS,('left','right')):
                v = c['bindings'][key]['policies']
                self.assertEqual(v[role]['wall_ns'],v[fixed]['wall_ns'])
                self.assertEqual(v[role]['strict'],v[fixed]['strict'])
                self.assertEqual(v[role]['vs_withheld']['switched'],0)

    def test_source_and_epoch(self):
        selected = grading.freeze(*self.args())
        for key in api.transfer.source_keys(self.room,1):
            self.physical['outcomes'][key] = sample(False)
        self.assertIsNone(self.card(selected)['paired']['matched']['all']['robust_rate'])
        self.assertEqual(grading.freeze(*self.args()),selected)
        old = self.physical['outcomes']
        key = next(iter(self.source_keys))
        old[key] = sample(not old[key]['strict'])
        with self.assertRaises(ValueError):
            self.card(selected)

    def test_tie_does_not_hide_original(self):
        for row in self.evidence['calls']:
            row['logits'] = [1.0,1.0]
        c = self.card()
        self.assertEqual(c['unique_ties'],len(self.texts))
        for role, obj in c['paired'].items():
            self.assertEqual(obj['all']['n'],12)
            self.assertEqual(obj['any_tie'],12)
            self.assertEqual(obj['distinct_without_ties']['n'],0)
            self.assertIsNone(obj['distinct_without_ties']['robust_rate'])

    def test_pair_truth_table(self):
        pair = [sample(True),sample(False)]
        opts = [pair]*4 + [[sample(True)]*2, [sample(False)]*2]
        votes = [[0,0],[1,1],[0,1],[1,0],[1,1],[0,1]]
        keys = [['c','d']]*5 + [['b','b']]
        v = grading.stability(keys,votes,opts,{'b'})
        self.assertEqual(v['all'],dict(n=6,stable=3,changed=3,one=4,both_right=1,both_wrong=1,
                         left_binding_only=1,right_binding_only=1,robust_rate=.25))
        self.assertEqual(v['same_and_tie'],1)
        self.assertEqual(v['distinct_without_ties']['n'],5)
        votes[-1] = [0,0]
        with self.assertRaises(ValueError):
            grading.stability(keys,votes,opts,set())

    def test_incomplete_wrong_or_duplicate(self):
        fresh = deepcopy(self.evidence)
        for case in ('missing','duplicate','mistimed','worker','nan','multi','stale'):
            self.evidence = deepcopy(fresh)
            rows = self.evidence['calls']
            if case == 'missing': rows.pop()
            if case == 'duplicate': rows[0] = rows[-1]
            if case == 'mistimed': rows[0]['wait_ns'] = 49
            if case == 'worker': self.evidence['worker'] = digest('wrong')
            if case == 'nan': rows[0]['logits'][0] = float('nan')
            if case == 'multi': rows[0]['logits'].append(0.0)
            if case == 'stale': rows[0]['question'] = digest('other')
            with self.assertRaises(ValueError):
                self.card()

    def test_order_and_seal(self):
        c = grading.freeze(*self.args())
        self.evidence['calls'].reverse()
        d = grading.freeze(*self.args())
        self.assertEqual(c['choices'], d['choices'])
        self.assertNotEqual(c['evidence'], d['evidence'])
        with self.assertRaises(ValueError):
            self.card(c)
        d['choices'][0]['matched'][0] ^= 1
        with self.assertRaises(ValueError):
            self.card(d)


if __name__ == '__main__':
    unittest.main()
