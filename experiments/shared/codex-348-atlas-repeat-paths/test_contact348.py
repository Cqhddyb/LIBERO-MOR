"""Boundary fixtures and full-panel attacks on the single-placement contact reader."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_contact348 as audit
from contact348 import a, cost as c


SCOPE = ('food', 'plate', {'other':'other_target','tray':'other_receiver','cup':'spare_mug'})


def fixture(ticks=0, mm=0, deg=0, end=(), fingers=0, held=True):
    by = {name:dict(contact_ticks=ticks if name=='cup' else 0, max_mm=mm, max_deg=deg) for name in SCOPE[2]}
    strict, relaxed = held and not end, held and set(end) <= {'plate'}
    term = dict(terminal_contact_steps={k:1 for k in end}, other_steps=fingers, other_total3=fingers>=3,
                other_run3=fingers>=3, goal_maintained=held, terminal_disallowed=sorted(set(end)-{'plate'}),
                strict=strict, relaxed=relaxed, relaxed_only=relaxed and not strict)
    ok = held and 'food' not in end and ticks <= 2 and mm <= 10+1e-9 and deg <= 10+1e-9
    return dict(terminal=term, collateral=dict(contact_ticks=ticks,by_body=by), quality=dict(tolerant=ok))


class Boundary(unittest.TestCase):
    def test_receiver_is_not_bystander(self):
        r = c.record(fixture(end=('plate',)), SCOPE)
        self.assertTrue(r['tolerant'] and r['relaxed'] and not r['strict'])
        self.assertEqual((r['end'],r['cost'][0]), ('receiver',0))

    def test_bystander_and_both(self):
        for names, label in [(('cup',),'bystander'),(('cup','plate'),'both')]:
            r = c.record(fixture(2,10,10,end=names,fingers=1), SCOPE)
            self.assertTrue(r['tolerant'] and not r['relaxed'] and not r['strict'])
            self.assertEqual(r['end'], label)

    def test_target_or_missing_goal_blocks_even_zero_contact_cost(self):
        for p in (fixture(end=('food',)), fixture(held=False)):
            r = c.record(p,SCOPE)
            self.assertFalse(any(r[k] for k in ('strict','released','tolerant','relaxed')))
            self.assertEqual(c.frontier({'a':r}, ['a']), [])

    def test_threshold_epsilon_no_contact_and_long_contact(self):
        self.assertTrue(c.record(fixture(2,10+1e-9,10+1e-9),SCOPE)['tolerant'])
        for v in ((0,10+2e-9,0),(1,0,10+2e-9),(3,0,0)):
            r = c.record(fixture(*v),SCOPE)
            self.assertTrue(r['strict'] and not r['tolerant'])

    def test_union_not_added_and_run3_is_not_total3(self):
        f = fixture(2,5,2,end=('cup','tray'),fingers=2)
        f['collateral']['by_body']['tray']['contact_ticks'] = 2
        self.assertEqual(c.record(f,SCOPE)['cost'][0], 2)
        f = fixture(3,0,0,fingers=3)
        f['terminal']['other_run3'] = False
        self.assertFalse(c.record(f,SCOPE)['run3'])

    def test_bad_finger_evidence(self):
        for f in (fixture(1, fingers=2), fixture(0,end=('cup',)), fixture(1,end=('tray',),fingers=1),
                  fixture(1,deg=181), fixture(279,fingers=279)):
            with self.assertRaises(ValueError):
                c.record(f,SCOPE)

    def test_no_synthetic_budget(self):
        rows = {k:dict(released=True,cost=v) for k,v in
                zip('abcdef', [(0,10,4),(1,3,2),(1,3,2),(2,5,6),(0,11,3),(0,0,0)])}
        rows['f']['released'] = False
        actual = c.frontier(rows, list(reversed(rows)))
        self.assertEqual([p['witness'] for p in actual], list('aeb'))
        self.assertEqual(actual[2]['ties'],2)
        self.assertEqual(actual, audit.surface_front(list(rows),{k:rows[k]['cost'] for k in 'abcde'}))


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design, cls.log = a.inputs()
        cls.rows = list(a.singles())
        cls.card = a.read(a.HERE/'contact.json')

    def test_two_recounts_and_order(self):
        self.assertEqual(c.encode(c.score(self.design,a.PLAN,self.log,a.EVENTS,reversed(self.rows))),
                         c.encode(self.card))
        audit.check(self.card)

    def test_monotone_grid_and_default(self):
        sweep = self.card['sweep']
        self.assertEqual(len(sweep),36)
        for left in sweep:
            for right in sweep:
                if all(left[k] <= right[k] for k in ('ticks','mm','deg')):
                    for p, before in left['coverage'].items():
                        for field, n in before.items():
                            self.assertLessEqual(n,right['coverage'][p][field])
            if (left['ticks'],left['mm'],left['deg']) == c.DEFAULT:
                for key in ('coverage','paired'):
                    self.assertEqual(left[key], self.card['endpoints']['tolerant'][key])

    def test_witness_counts(self):
        for p in self.card['peers'].values():
            rows = list(p['brief_or_discordant'].values())
            self.assertEqual(sum(1 <= r['cost'][0] <= 2 for r in rows),
                             sum(p['exposures']['brief_'+k]['n'] for k in ('within','outside')))
            for name in ('strict','relaxed'):
                pair = p[name+'_vs_tolerant']
                self.assertEqual(sum(r[name] != r['tolerant'] for r in rows),pair['left_only']+pair['right_only'])

    def test_role_and_region_binding(self):
        r = next(r for r in self.design['requests'] if len(r['predicates'])==1 and r['predicates'][0][0]=='in')
        target, box, by = c.resolve(r)
        self.assertEqual(box+'_contain_region',r['predicates'][0][2])
        self.assertEqual(set(by.values()),set(c.ROLES))
        self.assertNotIn(box,by)
        self.assertNotIn(target,by)
        for bad in (dict(r,prompt='other'),dict(r,scene_id='unknown'),dict(r,physical_sha256='0'*64)):
            with self.assertRaises(ValueError):
                c.resolve(bad)

    def test_missing_role_and_wrong_verdict_in_bound_record(self):
        proc = deepcopy(self.rows[0]['physical']['process'])
        req = next(e['request'] for batch in self.log['observations'].values() for e in batch
                   if e['key'] == self.rows[0]['key'])
        scope = c.resolve(next(r for r in self.design['requests'] if r['request_id']==req))
        p = deepcopy(proc)
        p['collateral']['by_body'].popitem()
        with self.assertRaisesRegex(ValueError,'physical bodies'):
            c.record(p,scope)
        proc['terminal']['relaxed'] = not proc['terminal']['relaxed']
        with self.assertRaisesRegex(ValueError,'terminal verdict'):
            c.record(proc,scope)

    def test_bad_inputs_fail_closed(self):
        bad = deepcopy(self.rows[0])
        bad['physical']['process']['collateral']['contact_ticks'] = -1
        for sample in (self.rows[:2], self.rows[:1]*2,[bad],[dict(key='foreign')]):
            with self.assertRaises(ValueError):
                c.score(self.design,a.PLAN,self.log,a.EVENTS,sample)
        with self.assertRaises(ValueError):
            c.score(self.design,a.PLAN,self.log,'1'*64,self.rows)

    def test_witness_tamper(self):
        card = deepcopy(self.card)
        next(g['frontier'][0] for g in card['peers']['tbd']['by_goal'] if g['frontier'])['witness'] = 'invalid'
        with self.assertRaises(ValueError):
            audit.check(card)


if __name__ == '__main__':
    unittest.main()
