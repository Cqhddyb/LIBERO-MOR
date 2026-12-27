import unittest

import check156 as c
import stopped156 as stop
import run156


class Closed(unittest.TestCase):
    def test_accounting(self):
        doc = stop.check()
        self.assertEqual(c.sha(c.encode(doc)), '720a75ba3ce25728d0c8b234fcd9fa88f2fe4434083cdcc9f0a7430b6aeedd14')
        self.assertIsNone(doc['full_results'])
        self.assertIsNone(doc['stop']['warning_to_slot'])
        self.assertEqual(doc['stop']['prior_policy_warnings'], [34, 35])
        self.assertEqual(len(doc['inventory']), 48)
        self.assertEqual([r['slot'] for r in doc['inventory'] if r['receipt']], list(range(32)))
        self.assertEqual(doc['statuses'], dict(replayed=32, primary_only=1,
                         incomplete_in_warning_batch=3, not_dispatched=12))

    def test_composition(self):
        report = stop.check()['verified_only']
        self.assertEqual(report['by_arm'], [6,8,4,6])
        self.assertEqual(report['orders_given_both_singles'], [4,6])
        self.assertEqual(report['sets']['candidate'], [0,1,3,5])
        self.assertEqual(report['candidates_without_any_negative_distance'], [1,3])
        for i in (2,7):
            a,b,ab,ba = report['groups'][i]['scores']
            self.assertTrue(a['witness'] and b['witness'] and ba['witness'])
            self.assertTrue(ab['boundary'])
            self.assertEqual(ab['order'], 'missing')
            self.assertFalse(ab['second_in_window'])

    def test_no_filling_or_relabeling(self):
        rows = stop.ledger()
        with self.assertRaises(ValueError):
            c.report(rows)
        rows[-1] = rows[-2]
        with self.assertRaises(ValueError):
            stop.summarize(rows)

    def test_no_continuation(self):
        for pilot in (True, False):
            with self.assertRaisesRegex(RuntimeError, 'permanently closed'):
                run156.run(None, pilot, None)
