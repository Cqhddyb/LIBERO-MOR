import unittest

import check156 as c


class Pilot(unittest.TestCase):
    def setUp(self):
        self.rows = c.read(c.HERE/'pilot.json')

    def test_four_actual_runs(self):
        result = c.report(self.rows, pilot=True)
        self.assertEqual(result['rows_sha256'], '864d1c070c71abcb4b7cf58981d078a27423bd7b40c58557f0104099bf1cc5bd')
        self.assertEqual(result['by_arm'], [1]*4)
        self.assertEqual(result['sets']['candidate'], [0])
        self.assertEqual(result['groups'][0]['cabinet']['middle']['negative'], 4)
        with self.assertRaises(ValueError):
            c.report(self.rows)

    def test_replay_bound_to_request(self):
        self.rows[0]['replay'] = self.rows[2]['replay']
        with self.assertRaises(ValueError):
            c.report(self.rows, pilot=True)

    def test_substitution_after_digest(self):
        for field in ('commands', 'states', 'joints'):
            q = self.rows[3]
            q['body']['prefix'][field] = '9'*64
            q['replay'] = c.sha(c.encode([q['key'], q['body']]))
            with self.assertRaisesRegex(ValueError, 'unequal first skill'):
                c.report(self.rows, pilot=True)
            self.setUp()

    def test_collision_geometry_must_be_matched(self):
        q = self.rows[0]
        q['body']['internal'] = []
        q['replay'] = c.sha(c.encode([q['key'], q['body']]))
        with self.assertRaisesRegex(ValueError, 'initial collision'):
            c.report(self.rows, pilot=True)
