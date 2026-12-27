import json
from pathlib import Path
import unittest

import language_independent_checker as audit


class HorizonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = json.loads((audit.HERE / 'language_events.json').read_bytes())

    def test_historical_censoring(self):
        out = audit.build(self.events)
        self.assertEqual(out, json.loads((audit.HERE / 'censoring.json').read_bytes()))
        for batch in audit.BATCHES:
            self.assertEqual(out[batch]['censored_at_first_goal'], 24)
            self.assertEqual(out[batch]['eligible_fixed_horizon'], 0)
            self.assertTrue(all(value is None for value in out[batch]['outcomes'].values()))

    def test_unobserved_is_not_false(self):
        audit.require_full_horizon(220, 220)
        for length in [0, 219, 221, None]:
            with self.assertRaises(ValueError):
                audit.require_full_horizon(length, 220)

    def test_rejects_repeated_row(self):
        with self.assertRaises(ValueError):
            audit.index([self.events['rows'][0]] * 24)

    def test_cross_batch_swap(self):
        with self.assertRaisesRegex(ValueError, 'identity drift|source drift'):
            audit.audit('063', self.events, {})


if __name__ == '__main__':
    unittest.main()
