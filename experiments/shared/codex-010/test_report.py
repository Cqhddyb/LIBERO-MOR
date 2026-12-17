import copy
import unittest

from report import HERE, PREV, read, stable, transitions, verify_prefix


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.ref = read(HERE / 'dev/oracle-0-0-0.json')['rows'][1]
        self.record = read(HERE / 'dev/oft-0-0-110.json')['rows'][1]
        self.prior = read(PREV / 'dev/oft-0-0.json')['rows'][1]

    def test_mismatch(self):
        for field in ['state', 'prefix', 'events', 'inputs']:
            r = copy.deepcopy(self.record)
            r['checkpoints']['110'][field] = 'wrong'
            with self.subTest(field=field), self.assertRaises(AssertionError):
                verify_prefix(r, self.ref, self.prior, 110, 60100)

    def test_bad_prefix_event(self):
        self.record['runs'][0][1] ^= 1
        with self.assertRaises(AssertionError):
            verify_prefix(self.record, self.ref, self.prior, 110, 60100)

    def test_different_windows(self):
        values = verify_prefix(self.record, self.ref, self.prior, 110, 60100)
        self.assertEqual(len(values), 170)
        self.assertTrue(stable(values[:115]))
        self.assertFalse(stable(values))
        self.assertFalse(stable([96]*9))
        self.assertTrue(stable([96]*10))

    def test_pair_directions(self):
        for a, b, key in ((0,0,'neither'), (1,0,'loss'), (0,1,'gain'), (1,1,'both')):
            counts = transitions(a,b)
            self.assertEqual((sum(counts.values()), counts[key]), (1, 1))


if __name__ == '__main__':
    unittest.main()
