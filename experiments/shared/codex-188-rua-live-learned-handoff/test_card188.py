import unittest

from test_check188 import fixture
from card188 import compare_writers, p, recount, summarize


class Scoring(unittest.TestCase):
    def test_complete_only(self):
        rows = list(map(fixture,range(4)))
        status = recount({-1:rows})
        self.assertIsNone(status['scores'])
        self.assertEqual(status['missing_groups'],list(range(1,32)))
        with self.assertRaises(ValueError):
            recount({-1:rows[:3]})
        d = summarize([(0,rows)])
        self.assertEqual(d['arms']['SD145']['returned'],15)
        self.assertEqual(d['arms']['DD145']['discarded_commands'],10)
        self.assertEqual(d['arms']['DD140']['discarded_commands'],0)
        self.assertEqual(d['writer_DD_to_SD']['145']['compared_queries'],29)
        self.assertEqual(d['boundary_140_to_145']['SD']['events']['strict']['gain'],0)

    def test_comparison_schedules(self):
        a,b,c,d = [fixture(i)['wire'] for i in range(4)]
        for bad in (a,c,d):
            with self.assertRaises(ValueError):
                compare_writers(a,bad)
        d['queries'][15]['packet'] = '7'*64
        self.assertEqual(compare_writers(c,d)['frames_with_differences']['packet'],[145])
        d['queries'][15]['frame'] = 150
        with self.assertRaises(ValueError):
            compare_writers(c,d)

    def test_complete_strata(self):
        report = recount({s:[fixture(i) for i in p.slots(s)] for s in range(-1,8)})
        self.assertEqual(report['verified'],128)
        self.assertEqual(report['scores']['all']['matches']['DD']['native'],32)
        self.assertEqual(report['scores']['all']['writer_DD_to_SD']['140']['compared_queries'],896)
        for room in p.bank.ARENAS:
            self.assertEqual(report['scores'][room]['requests'],8)
