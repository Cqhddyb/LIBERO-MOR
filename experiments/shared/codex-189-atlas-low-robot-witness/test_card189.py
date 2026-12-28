import unittest

import card189 as c
from test_run189 import fixture


class Count(unittest.TestCase):
    def test_no_partial_score(self):
        pilot = c.read(c.HERE/'pilot.json')
        self.assertIsNone(c.analyze(pilot)['summary'])
        with self.assertRaises(ValueError):
            c.analyze(pilot[:-1])
        with self.assertRaises(ValueError):
            c.analyze(pilot[1:]+pilot[:1])

    def test_one_and_both(self):
        rows = list(map(fixture,range(180)))
        total = c.analyze(rows)['summary']
        self.assertEqual(total['counts']['total']['both'],90)
        self.assertEqual(total['object_pairs_in_all_cells'],10)
        for i in (0,1,2):
            d = rows[i]
            d['physical']['events'][0][2] = None
            d['replay'] = c.sha(c.encode(d['physical']))
        total = c.analyze(rows)['summary']
        self.assertEqual(total['counts']['total']['both'],88)
        self.assertEqual(total['counts']['total']['one'],1)
        self.assertEqual(total['counts']['total']['none'],1)
        self.assertEqual(total['first_missing_criterion']['both_carried'],3)
        self.assertEqual(total['object_pairs_in_all_cells'],9)
        self.assertEqual(total['counts']['total']['strict'],180)
