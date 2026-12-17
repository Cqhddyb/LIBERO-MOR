import copy
import unittest

from score import HERE, TEN, flags, gates, read, unpack, verify


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.ctrl = read(TEN / 'dev/oracle-0-0-0.json')['rows'][0]
        self.rows = {b: read(HERE / 'dev' / f'smol-0-0-{b}.json')['rows'][0]
                     for b in ('approach', 'hold', 'drop')}
        self.rows['witness'] = read(HERE / 'dev/oracle-0-0-drop.json')['rows'][0]
        self.traces = {b: unpack(r, 280 if b == 'approach' else 365) for b, r in self.rows.items()}

    def test_bad_event_or_prefix(self):
        for h in ['events', 'state', 'prefix', 'inputs']:
            r = copy.deepcopy(self.rows['drop'])
            r['checkpoints']['110'][h] = 'e'*64
            with self.subTest(h=h), self.assertRaises(AssertionError):
                verify(r, self.ctrl, 'drop', 'smol')

    def test_no_credit_for_prefix(self):
        prefix = self.traces['drop'][:130]
        self.assertTrue(flags(prefix, 'original_A')['lift'])
        self.assertFalse(flags((prefix + [0]*150)[130:], 'original_A')['held'])

    def test_drop_threshold_and_contact(self):
        def check():
            return gates(**self.rows, traces=self.traces)
        self.assertEqual(check()['witnessed_pair'], 1)
        self.traces['drop'][125] |= 32768 | 2
        self.assertEqual(check()['drop_ok'], 0)
        self.traces['drop'][125] &= ~2
        p = self.rows['drop']['checkpoints']
        p['130']['height'] = p['110']['height'] - .049
        self.assertEqual(check()['pair_ok'], 0)

    def test_accidental_entry_or_bad_approach(self):
        self.traces['hold'][119] |= (32 << 7) | 32768
        self.rows['approach']['approach_xy'] = .031
        result = gates(**self.rows, traces=self.traces)
        self.assertEqual((result['approach_ok'], result['outside'], result['pair_ok']), (0, 0, 0))

    def test_contact_and_release_loss(self):
        self.assertTrue(flags([96]*10 + [0], 'original_A')['lost_release'])
        self.assertFalse(flags([0] + [96]*9, 'original_A')['target_free_10'])
        for bit, released in [(0, True), (2, False)]:
            result = flags([32768 | 32 | bit]*10, 'original_A')
            self.assertEqual((result['in_10'], result['target_free_10'], result['clear_10']), (1, released, 0))

    def test_B_target(self):
        v = 32768 | (6 << 7)
        self.assertTrue(flags([v]*10, 'swapped_B')['first_target'])
        self.assertTrue(flags([v]*10, 'swapped_A')['first_other'])
        self.assertTrue(flags([0]*10, 'original_A')['no_grasp'])


if __name__ == '__main__':
    unittest.main()
