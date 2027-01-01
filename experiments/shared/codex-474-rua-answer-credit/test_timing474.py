"""Exact timing boundaries, crossed-camera exclusions, and independent answer and receipt seals."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import timing474 as t
from timing474 import cli as c, pin


class Test(unittest.TestCase):
    def setUp(self):
        panel = c.read(c.CROSS/'panel.json')
        # Fixture: correct for all coherent questions, no physical score for the other 64.
        keys = {k:code[0]==code[-1] for row in panel['rows'] for code,k in row['keys'].items()}
        self.actor = pin('not a policy')
        self.ledger = dict(panel=c.PANEL,actor=self.actor,answers=keys)
        self.seal = pin(self.ledger)
        self.timings = {k:dict(generation_ns=1,roundtrip_ns=1) for k in keys}
        self.timers = dict(panel=c.PANEL,actor=self.actor,ledger=self.seal,timings=self.timings)

    def score(self):
        return c.score(self.actor,self.ledger,self.seal,self.timers,pin(self.timers))

    def test_boundaries(self):
        slot = 39*c.TICK_NS
        for h in (150,210):
            task = (279-h)*c.TICK_NS
            for ns,status in ((1,'active'),(slot,'active'),(slot+1,'slot_expired'),
                              (task,'slot_expired'),(task+1,'task_expired')):
                x = c.clock(dict(generation_ns=1,roundtrip_ns=ns),h)
                self.assertEqual(x['status'],status)
                self.assertEqual(x['first_miss'],'fits' if ns<=slot else 'exchange')
        self.assertEqual(c.clock(dict(generation_ns=slot+1,roundtrip_ns=slot+1),150)['first_miss'],'generation')

    def test_timer_types(self):
        for a,b in [(0,1),(True,1),(1,True),(1,1.),(2,1),(1,2**63)]:
            with self.assertRaises(ValueError):
                c.clock(dict(generation_ns=a,roundtrip_ns=b),150)
        with self.assertRaises(ValueError):
            c.clock(dict(generation_ns=1,roundtrip_ns=2),151)

    def test_excluded_still_bound(self):
        before = self.score()
        self.assertEqual(before['overall']['correct_and_available'],64)
        self.assertEqual(before['overall']['correct_when_available']['rate'],1.)
        panel = c.read(c.CROSS/'panel.json')
        k = panel['rows'][0]['keys']['HLL']
        self.timings[k]['roundtrip_ns'] = 10**10
        after = self.score()
        self.assertNotEqual(before['timers'],after['timers'])
        self.assertEqual(before['rows'],after['rows'])
        del self.timings[k]
        with self.assertRaises(ValueError):
            self.score()

    def test_no_opportunity(self):
        for timer in self.timings.values():
            timer['roundtrip_ns'] = 2_000_000_000
        counts = self.score()['overall']
        self.assertIsNone(counts['correct_when_available']['rate'])
        self.assertEqual(counts['late_but_correct'],64)
        self.assertEqual(counts['first_miss']['exchange'],64)

    def test_ledger_bindings(self):
        for k in ('ledger','actor','panel'):
            fake = dict(self.timers,**{k:'0'*64})
            with self.assertRaises(ValueError):
                c.score(self.actor,self.ledger,self.seal,fake,pin(fake))
        with self.assertRaises(ValueError):
            c.score(self.actor,self.ledger,self.seal,self.timers,'a'*64)
        self.ledger['answers'].popitem()
        with self.assertRaises(ValueError):
            self.score()

    def test_strata_are_disjoint(self):
        keys = [k for k,a in c.aligned(c.read(c.CROSS/'panel.json'),
                c.cross.score(c.read(c.CROSS/'panel.json'),self.ledger['answers'])) if a['wording']=='reversed']
        for k in keys:
            self.timings[k]['roundtrip_ns'] = 9_000_000_000
        x = self.score()
        self.assertEqual(x['overall']['available'],32)
        for split in x['groups'].values():
            self.assertEqual(split['original']['available'],16)
            self.assertEqual(split['reversed']['status']['task_expired'],16)

    def test_published(self):
        z = t.example()
        self.assertEqual(z,c.read(HERE/'clocks.json'))
        self.assertEqual(pin(z),'3a053a968bc8037ed02e35cfcd5cbcf48a2d410b42da15e2b62c623bf2117632')
        self.assertNotEqual(z['cases']['2B']['actor'],z['cases']['8B']['actor'])
        for n,x in z['cases'].items():
            self.assertEqual(x['overall']['correct'],31 if n=='2B' else 32)
            self.assertEqual(x['overall']['first_miss']['generation'],64)
            self.assertEqual(x['excluded_conflicts'],64)
            self.assertFalse(x['certified'])


if __name__=='__main__':
    unittest.main()
