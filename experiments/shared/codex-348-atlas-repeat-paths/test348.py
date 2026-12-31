"""Synthetic edge cases and full archived-panel adversarial checks."""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive348 as a
import audit348
from archive348 import paths as p


class Events(unittest.TestCase):
    def test_onsets(self):
        for seq in ([], [8]):
            self.assertIsNone(p.second(seq))
        self.assertEqual(p.second([3,9,15]),9)
        for invalid in ([2,8], [3,8], [True], [3,9,9], [7,281], [8.0], {}, None):
            with self.assertRaises(ValueError):
                p.second(invalid)

    def test_confirmation_inclusive(self):
        event = dict(first=dict(ticks=50),strict=True,tolerant=False,
                     quality=dict(first_pass=False,with_light_contact=False))
        self.assertEqual(p.classify(event,50,51)['before'],'close_only')
        self.assertEqual(p.classify(event,None,50)['before'],'grip_only')
        self.assertEqual(p.classify(event,20,50)['before'],'both')
        late = p.classify(event,51,100)
        self.assertTrue(late['flags']['strict_no_early_repeat'])
        self.assertFalse(late['flags']['strict_no_repeat_anytime'])
        self.assertFalse(late['flags']['first_pass'])
        self.assertTrue(late['flags']['strict_only'])
        self.assertEqual(late['full'],'both')

    def test_lost_and_never_are_distinct(self):
        e = dict(first=None,strict=False,tolerant=True,quality=dict(first_pass=False,with_light_contact=True))
        x = p.classify(e,16,25)
        self.assertEqual((x['group'],x['before'],x['full']),('never',None,'both'))
        self.assertTrue(x['flags']['tolerant_only'] and x['flags']['light_contact'])
        self.assertEqual(p.classify(dict(e,first={'ticks':25}),16,25)['group'],'lost')

    def test_exact_unequal_surfaces(self):
        # 0: failed, 1: strict only via early repeat, 2: no-repeat strict.
        a1, a2 = (0,0,1,2), (0,1,1,2,2)
        cells = [dict(n=len(row),strict=sum(x>0 for x in row),early=row.count(2)) for row in (a1,a2)]
        for k in range(1,5):
            pairs = list(product(combinations(a1,k),combinations(a2,k)))
            s, d = (p.chance(cells,f,k) for f in ('strict','early'))
            for i,fold in enumerate((any,all)):
                hits = sum(fold(max(seq)>0 for seq in sample) and not fold(2 in seq for seq in sample)
                           for sample in pairs)
                self.assertEqual(s[i]-d[i],Fraction(hits,len(pairs)))

    def test_do_not_drop_a_shorter_surface(self):
        for k in (0, 2, True):
            with self.assertRaises(ValueError):
                p.chance([{'n':1, 'strict':0},{'n':10, 'strict':5}], 'strict', k)

    def test_no_single_surface_repeat_credit(self):
        cells = [[{'n':2,'strict':2}],[{'n':1,'strict':1},{'n':2,'strict':0}]]
        self.assertEqual(p.coverage(cells,'strict'),dict(requests=3,cells=2,goals=2,every_surface=0))


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.log = a.inputs()
        cls.rows = list(a.singles())

    def test_published_card(self):
        archived = a.read(a.HERE/'card.json')
        self.assertEqual(a.encode(p.score(self.plan,a.PLAN,self.log,a.EVENTS,reversed(self.rows))),a.encode(archived))
        audit348.check(archived)

    def test_denies_missing_duplicate_foreign(self):
        for sample in (self.rows[:1], self.rows[:1]*2, [{'key':'foreign'}]):
            with self.assertRaises(ValueError):
                p.score(self.plan,a.PLAN,self.log,a.EVENTS,sample)

    def test_denies_tampered_physics(self):
        row = deepcopy(self.rows[0])
        row['physical']['process']['close_segments'].append(279)
        with self.assertRaisesRegex(ValueError,'unbound evidence'):
            p.score(self.plan,a.PLAN,self.log,a.EVENTS,[row])

    def test_detects_inconsistent_even_after_rehash(self):
        row = deepcopy(self.rows[0])
        e = next(x for batch in self.log['observations'].values() for x in batch if x['key']==row['key'])
        r = next(x for x in self.plan['requests'] if x['request_id']==e['request'])
        proc = row['physical']['process']
        proc['regrasp'] = not proc['regrasp']
        row['replay'] = p.pin(row['physical'])
        with self.assertRaisesRegex(ValueError,'repeat flags'):
            p.trace(r,dict(e,raw=p.pin(row),replay=row['replay']),row)

    def test_checks_joint_rows_before_selection(self):
        log = deepcopy(self.log)
        next(e for e in log['observations']['tbd'] if e['quality'] is None)['full']['ticks'] = 280
        with self.assertRaisesRegex(ValueError,'lockstep time'):
            p.score(self.plan,a.PLAN,log,p.pin(log),[])

    def test_rejects_competing_anchors(self):
        for x,y in ((a.PLAN,'0'*64),('0'*64,a.EVENTS)):
            with self.assertRaises(ValueError):
                p.score(self.plan,x,self.log,y,[])


if __name__ == '__main__':
    unittest.main()
