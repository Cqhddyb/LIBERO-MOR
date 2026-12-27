import unittest

import audit155 as a


class Full(unittest.TestCase):
    def test_do_not_count_adaptive_attempts_as_new_tasks(self):
        rows, last = a.audit()
        self.assertEqual([sum(x['witness'] for x in rows if x['version'] == v) for v in a.PINS], [4, 1, 1, 1])
        self.assertEqual(last['open_middle'], 'v4')
        self.assertEqual([x['op'] for x in rows if not x['witness'] and last[x['op']] == x['version']], ['open_middle'])
        self.assertEqual([x['initial']['negative'] for x in rows[-2:]], [4, 0])

    def test_contact_is_not_overlap(self):
        self.assertEqual(a.separation([[-1, 0, .0], [-1, 2, -.001]], 0)['negative'], 0)
        self.assertIsNone(a.separation([], 0)['min_m'])
        with self.assertRaises(ValueError):
            a.separation([[-1, 0, float('nan')]], 0)
