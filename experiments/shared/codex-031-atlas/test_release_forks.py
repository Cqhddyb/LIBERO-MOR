import unittest
from copy import deepcopy
from unittest.mock import patch

import release_forks as forks


class Forks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, _ = forks.inputs('dev')

    def test_opportunity(self):
        cells, jobs = forks.schedule(self.rows)
        self.assertEqual([c['reason'] for c in cells],['eligible','wrong_route','eligible','eligible'])
        self.assertEqual([t for _,t in jobs.values()],['RETRY','RETRY','RETRY','RETRACT'])
        self.assertEqual(cells[0]['branches']['RETRACT'],self.rows[1]['key'])
        self.assertNotIn(self.rows[-1]['key'],cells[-1]['branches'].values())
        with self.assertRaisesRegex(ValueError, 'missing'):
            forks.report('dev',[])

    def test_exclusions(self):
        normal, fault = deepcopy(self.rows[:2])
        fault['physical']['target_mask'] = 0
        self.assertEqual(forks.reason(normal, fault),'target_not_held')
        normal['physical']['held'] = ['other']
        self.assertEqual(forks.reason(normal, fault),'normal_bilateral')
        fault['physical']['changed'] = []
        self.assertEqual(forks.reason(normal, fault),'no_intervention')
        normal['physical']['prefixes']['220'][0] = 'f'*64
        self.assertEqual(forks.reason(normal, fault),'prefix_mismatch')
        with patch.object(forks,'inputs',return_value=([normal,fault],'fake')):
            self.assertIsNone(forks.report('dev',[])['summary']['retry_rescue_fraction'])

    def test_fork_hash_and_contacts(self):
        parent = self.rows[1]
        alternative = deepcopy(parent['physical'])
        self.assertTrue(forks.equivalent(parent,alternative))
        alternative['prefixes']['240'][1] = 'd'*64
        self.assertFalse(forks.equivalent(parent,alternative))
        alternative = deepcopy(parent['physical'])
        alternative['held'] = []
        self.assertFalse(forks.equivalent(parent,alternative))
        self.assertNotEqual(forks.key(parent,'RETRY'),forks.key(parent,'RETRACT'))
        _, jobs = forks.schedule(self.rows[:2]*2)
        self.assertEqual(len(jobs),1)


if __name__ == '__main__': unittest.main()
