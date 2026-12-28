from copy import deepcopy
import unittest

import card177 as card


class Summary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parts = {-1:card.read(card.HERE/'pilot.json')}
        cls.rows = list(card.inventory(parts)[1].values())

    def test_exact_opportunities_and_horizon(self):
        single = card.summarize(self.rows[:4],280)
        dual = card.summarize(self.rows[4:],560)
        self.assertEqual((single['steps'],single['policy_calls']),(1120,96))
        self.assertEqual((dual['steps'],dual['policy_calls']),(1120,94))
        self.assertEqual(single['events']['lost_by_end']['yes'],1)
        self.assertEqual(single['events']['strict20']['n'],1)
        self.assertEqual(dual['final_local_histogram'],[2,0,0])
        self.assertIsNone(dual['events']['strict20']['rate'])
        with self.assertRaises(ValueError):
            card.summarize(self.rows,560)
        with self.assertRaises(ValueError):
            card.summarize([],280)

    def test_cannot_upgrade_missing_survival(self):
        trial,flags,record = self.rows[0]
        self.assertIsNone(flags['strict20'])
        with self.assertRaises(ValueError):
            card.summarize([(trial,dict(flags,strict20=False),record)],280)

    def test_second_policy_agrees_on_instances(self):
        first = card.archive.roster()[0]
        self.assertEqual(card.second_policy(first),card.keys(first))
        partial = deepcopy(first)
        partial['starts'].pop()
        with self.assertRaises(ValueError):
            card.second_policy(partial)
