from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import freeze178 as f
import run178 as r


class Questions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.catalog,cls.pin = f.locked()

    def test_schedule(self):
        self.assertEqual(self.pin,r.ROSTER)
        self.assertEqual(len(self.catalog),320)
        self.assertEqual(len(self.plan['known']),80)
        self.assertEqual(len(r.partition(self.plan,'pilot')),12)
        self.assertEqual(len(r.partition(self.plan,'rest')),228)
        self.assertEqual(set(self.catalog),set(self.plan['known'])|set(self.plan['todo']))

    def test_equivalent_instructions_not_different_actions(self):
        for i,c in enumerate(f.PLAN):
            slots = self.plan['slots'][4*i:4*i+4]
            self.assertEqual(sum(s['online'] for s in slots),1)
            self.assertEqual(sum(s['actual_goal'] for s in slots),2)
            self.assertEqual(len({s['truth'] for s in slots if s['actual_goal']}),1)
            unchanged = set()
            for s in slots:
                q = self.catalog[s['key']]
                m = f.model.original(q['meta'])
                self.assertEqual(s['index'],i)
                before = f.wire.ORDERS.index(m['instruction'])
                after = before%2 ^ f.wire.UPDATES.index(m['update'])
                self.assertEqual(before//2,c.item)
                self.assertEqual('pr'[after],s['goal'][1])
                self.assertEqual(set(m),{'stage','instruction','update','history','opening'})
                unchanged.add(f.encode([q['rgb'],m['history'],m['opening']]))
            self.assertEqual(len(unchanged),1)

    def test_forged_input(self):
        bindings = deepcopy(self.plan['bindings'])
        key = next(iter(self.plan['known']))
        bindings[key]['query'] = '3'*64
        with self.assertRaises(ValueError):
            f.assemble(bindings)
        bad = dict(self.plan,todo=[key]+self.plan['todo'][1:])
        with self.assertRaises(ValueError):
            r.partition(bad,'pilot')

    def test_wrong_terminal_evidence(self):
        row = deepcopy(f.evidence()['records'][0]['row'])
        with self.assertRaises(ValueError):
            f.label(row,'br')
        row['physical']['endpoint']['predicates']['ap'] = False
        with self.assertRaises(ValueError):
            f.label(row,'ap')
        with self.assertRaises(ValueError):
            f.alternative(f.PLAN[0].meta([],0.1),'p',False)

    def test_pending_and_repeated_session(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(ValueError):
                r.authorize(root,'pilot',None,self.plan,self.catalog)
            (root/'issue.pending').touch()
            with self.assertRaisesRegex(ValueError,'uncertain'):
                r.authorize(root,'rest',None,self.plan,self.catalog)

    def test_profile(self):
        gates = f.evidence()['gates']
        self.assertEqual(len(set(map(r.profile,gates.values()))),1)
        gate = deepcopy(next(iter(gates.values())))
        gate['threads'] = 12
        with self.assertRaises(ValueError):
            r.profile(gate)
