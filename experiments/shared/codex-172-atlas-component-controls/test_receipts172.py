from copy import deepcopy
import unittest

import plan172 as p
import receipts172 as r


class PhysicalGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = p.read(p.HERE/'pilot.json')

    def test_pilot_only_does_not_score(self):
        status,docs = r.inventory({-1:self.pilot})
        self.assertEqual(status['bindings'],{'-1':r.PILOT})
        self.assertEqual(list(docs),list(range(4)))
        self.assertFalse(status['complete'])
        self.assertIsNone(status['scores'])
        self.assertEqual(status['pending'],list(range(4,316)))

    def test_no_unverified_partitions(self):
        for parts in ({},{0:self.pilot},{-1:self.pilot[1:]},{-1:self.pilot[::-1]},
                      {-1:self.pilot,0:self.pilot},{-1:self.pilot,6:self.pilot}):
            with self.assertRaises(ValueError):
                r.inventory(parts)

    def test_no_unverified_cost_or_computation(self):
        for path,value in [('exclusive_at_end',False),('ticket.profile',None),('result.replay','f'*64),
                           ('result.online.clock.full.sim_s',28),('result.online.clock.full.blocked_s',0)]:
            doc = deepcopy(self.pilot[0])
            row = doc
            for key in path.split('.')[:-1]:
                row = row[key]
            row[path.split('.')[-1]] = value
            with self.assertRaises(ValueError):
                p.check(0,doc)

    def test_contact_reconstruction_independent_of_digest(self):
        for path in ('quality.tolerant','quality.first_pass','regrasp','targets_released','collateral.minimal_effect'):
            row = deepcopy(self.pilot[0]['result'])
            obj = row['physical']['process']
            for key in path.split('.')[:-1]:
                obj = obj[key]
            key = path.split('.')[-1]
            obj[key] = not obj[key]
            with self.assertRaises(ValueError):
                r.events(p.branch(0)[0],row)
