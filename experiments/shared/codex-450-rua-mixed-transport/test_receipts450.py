"""Mutation checks on copies of a sealed control. No simulation, policy request or replay."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import transport450 as study
from transport450 import host, digest, lift


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = lift.catalog()
        cls.order = study.read(study.ORDER)
        cls.plan = cls.order['plans']['C']
        cls.pin = digest(cls.plan)
        cls.s, = [s for s in cls.cat['starts'] if s['id']=='438-14']
        cls.ev,cls.report = study.public(cls.cat,cls.order,'C')

    def audit(self,ev):
        return host.verify(self.cat,self.plan,self.pin,ev,digest(ev))

    def test_original(self):
        self.assertEqual(self.audit(self.ev),self.report)
        self.assertEqual(self.report['window']['loaded'],4)
        self.assertEqual(self.report['card']['next_direct'],4)
        self.assertEqual(self.report['transport']['returned'],88)

    def test_incomplete_or_permuted(self):
        for units in (self.ev['units'][:-1],self.ev['units'][::-1],self.ev['units'][:1]*4):
            with self.assertRaises(ValueError):
                self.audit(dict(self.ev,units=units))

    def test_mismatched_replay(self):
        for field in ('state','contacts','grip','applied','axes'):
            ev = deepcopy(self.ev)
            ev['units'][0]['slices'][14][field] = 'a'*64
            with self.assertRaises(ValueError):
                self.audit(ev)
        ev = deepcopy(self.ev)
        ev['units'][0]['record']['signals'][0][2] += 1
        with self.assertRaises(ValueError):
            self.audit(ev)

    def test_wrong_writer_or_load_time(self):
        for change in ('writer','frame','return','sim','wait','wall','camera','wrist','truncation'):
            ev = deepcopy(self.ev)
            unit = ev['units'][0]
            tr = unit['trace']
            if change=='writer':
                tr['blocks'][12]['writer'] = 'skill'
            if change=='frame':
                tr['blocks'][0]['skill_packet'] = '0'*64
            if change=='return':
                tr['grants'][11]['end'] += 1
            if change in ('sim','wait','wall'):
                unit['record'][{'sim':'sim_us','wait':'wait_ns','wall':'wall_ns'}[change]] = 1
            if change=='camera':
                tr['camera']['captures'] += 1
            if change=='wrist':
                unit['first']['payload']['wrist'] = '0'*64
            if change=='truncation':
                tr['blocks'][-1]['used'] = 12
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.audit(ev)

    def test_tail_bound_even_if_not_applied(self):
        ev = deepcopy(self.ev)
        unit = ev['units'][0]
        unit['trace']['blocks'][-1]['proposal'] = 'f'*64
        with self.assertRaises(ValueError):
            self.audit(ev)
        # Even if a dishonest publisher recomputes the internal commitment, the preregistered
        # episode digest for this particular controlled intervention must not change.
        unit['attested'] = host.proof(self.s,unit)
        with self.assertRaises(ValueError):
            study.report(self.cat,self.order,'C',ev)


if __name__=='__main__':
    unittest.main()
