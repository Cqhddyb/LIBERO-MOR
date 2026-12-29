from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import check_feedback as host
import card269 as card
import independent269 as independent


class Reader(unittest.TestCase):
    def test_fixture_binding(self):
        v = card.read('pilot', card.PILOT)
        self.assertRaises(ValueError, card.matching, v)
        self.assertRaises(ValueError, card.read, 'pilot', 'f'*64)
        self.assertRaises(ValueError, independent.load, card.HERE / 'pilot.json.gz', 'f'*64, canonical=True)

    def test_published_panel(self):
        doc = card.verify()
        self.assertEqual(independent.verify(), card.pin(doc))
        self.assertEqual(doc['new_policy_calls'], 0)
        for side in ('development', 'transfer'):
            for mode, result in doc[side].items():
                self.assertIsNone(result['events']['strict']['restoration_rate'])
                self.assertEqual(result['events']['strict']['n'], 16 if side == 'development' else 64)

    def test_complete_but_reordered(self):
        rows = card.read('pilot', card.PILOT) + card.read('rest', independent.REST)
        rows[-2:] = reversed(rows[-2:])
        self.assertRaises(ValueError, card.matching, rows)

    def test_wrong_branch(self):
        v = card.read('pilot', card.PILOT)
        self.assertRaises(ValueError, card.validate, 0, v[1])
        row = deepcopy(v[0])
        row['physical']['changed'] = [239]
        row['replay'] = card.pin(row['physical'])
        self.assertRaises(ValueError, card.validate, 0, row)

    def test_unchanged_wire_does_not_prove_correct_judge(self):
        v = deepcopy(card.read('pilot', card.PILOT)[0])
        p = v['physical']
        t = p['process']['terminal']
        t['strict'] = not t['strict']
        v['replay'] = card.pin(p)
        self.assertRaises(ValueError, card.validate, 0, v)
        self.assertRaises(ValueError, independent.events, p['process'], p['mask'], 'chocolate_pudding_1')

    def test_reordered_roster(self):
        keys = ['p', 'q']
        sample = {'p': dict(reference=True, frozen=False, feedback=True),
                  'q': dict(reference=True, frozen=True, feedback=False)}
        digest = host.freeze(keys)
        doc = host.compare(keys, digest, sample)
        self.assertEqual(doc['restoration_rate'], 1)
        self.assertEqual(doc['lost_only_with_feedback'], 1)
        self.assertRaises(ValueError, host.compare, keys[::-1], digest, sample)
        self.assertRaises(ValueError, host.compare, keys, digest, {'p': sample['p']})
        for bad in ('ab', ['p', 'p'], [' '], [None]):
            self.assertRaises(ValueError, host.freeze, bad)

    def test_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as root:
            f = Path(root) / 'values.json'
            f.write_text('{"a":{"feedback": true,"feedback": false}}')
            self.assertRaises(ValueError, host.load, f)

    def test_changed_denominator(self):
        result = host.compare(['a'], host.freeze(['a']), {'a': dict(reference=True, frozen=False, feedback=True)})
        independent.check_counts(['101'], result)
        result['lost_when_frozen'] = 0
        self.assertRaises(ValueError, independent.check_counts, ['101'], result)


if __name__ == '__main__':
    unittest.main()
