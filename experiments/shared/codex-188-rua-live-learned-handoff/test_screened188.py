from copy import deepcopy
import unittest

import screened188 as screen
from test_check188 import fixture


class Accounting(unittest.TestCase):
    def test_do_not_publish_incomplete_scores(self):
        first = screen.read(screen.HERE/'pilot.json')
        partial = screen.recount({-1:first})
        self.assertIsNone(partial['scores'])
        self.assertEqual(partial['unresolved'],list(range(4,128)))
        with self.assertRaises(ValueError):
            screen.recount({-1:first,3:[fixture(i) for i in screen.slots(3)]})

    def test_reject_changed_exclusion(self):
        for i in (18,64):
            bad = deepcopy(screen.read(screen.HERE/f'quarantine{i}.json'))
            bad['exclusive_at_end'] = True
            with self.assertRaises(ValueError):
                screen.res.quarantined(bad)

    def test_full_denominator_when_available(self):
        if not all((screen.HERE/f'interrupted{s}.json.gz').is_file() for s in (3,7)):
            self.skipTest('in progress')
        parts = screen.load()
        doc = screen.recount(parts)
        self.assertEqual((doc['accounted'],doc['exclusive'],doc['paired_arms']),(128,126,120))
        self.assertFalse(doc['all_exclusive'])
        self.assertEqual(doc['omitted_groups'],[4,16])
        self.assertEqual(doc['scores']['all']['requests'],30)
        self.assertEqual(sum(doc['scores'][k]['requests'] for k in screen.bank.ARENAS),30)
        with self.assertRaises(ValueError):
            screen.card.recount(parts)
        del parts[3]
        self.assertIsNone(screen.recount(parts)['scores'])
