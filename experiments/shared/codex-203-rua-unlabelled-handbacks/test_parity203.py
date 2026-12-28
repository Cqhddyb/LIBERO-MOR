import unittest

import parity203 as parity


class HistoricalParity(unittest.TestCase):
    def test_only_visible_fields(self):
        roster = parity.manifest()
        self.assertEqual(len(roster['returns']),46)
        self.assertTrue(all(set(row)=={'motion','rgb','instruction','horizon'} for row in roster['returns']))
        self.assertEqual(parity.api.register(roster,unlabelled=True)[1],parity.exam.frozen()[1])

    def test_bound_recount(self):
        result = parity.check()
        self.assertEqual(parity.sha(parity.encode(result)),'e23a6a65b25e5f3b5d7107de111102125c6c17b4e1633c9fd285364c3154123c')
        a = result['actions']
        self.assertEqual((a['questions'],a['unique_observed'],a['unique_gray'],a['shared_observed']),(177,138,39,0))
        self.assertEqual((a['stable'],a['changed_by_rotation'],a['unresolved']),(35,11,0))
        self.assertEqual((result['new_robot_trials'],result['new_model_calls']),(0,0))
        self.assertIsNone(a['physical_score'])
