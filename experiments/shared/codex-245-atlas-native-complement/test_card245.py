"""Use only the published full panel or labelled synthetic controls."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import card245 as card


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.data = {k: {i: {'event': {'strict': b}} for i, b in enumerate(bits)} for k, bits in
                     [('molmo', (True, False, True, False)), ('tbd', (True, True, False, False))]}
        self.margins = {k: dict(requests=4, strict=dict(yes=2, n=4)) for k in self.data}

    def test_overlap_not_implied_by_equal_margins(self):
        self.assertEqual(card.contrast(range(4), self.data, self.margins),
                         dict(both=1, molmo_only=1, tbd_only=1, neither=1))
        self.data['tbd'] = deepcopy(self.data['molmo'])
        self.assertEqual(card.contrast(range(4), self.data, self.margins)['both'], 2)

    def test_mismatch(self):
        for ids in ([0, 1, 2, 2], [0, 1, 2], [0, 1]):
            with self.assertRaises(ValueError):
                card.contrast(ids, self.data, self.margins)
        self.data['molmo'][1]['event']['strict'] = 0
        with self.assertRaisesRegex(ValueError, 'unobserved'):
            card.contrast(range(4), self.data, self.margins)

    def test_pilot_alone_is_not_a_released_panel(self):
        with tempfile.TemporaryDirectory() as root:
            f = 'native-pilot.json'
            (Path(root)/f).write_bytes((card.HERE/f).read_bytes())
            with self.assertRaisesRegex(ValueError, 'chain'):
                card.recount(Path(root))

    def test_published(self):
        data = card.recount()
        self.assertEqual(card.pin(card.read(card.HERE/'card.json')), card.pin(data))
        self.assertEqual(data['queries'], dict(molmo=10640, tbd=8930))
        for key, rows in data['policies'].items():
            self.assertEqual(rows['all']['starts']['n'], 95)
            self.assertEqual([rows[tag]['requests'] for tag in ('low', 'sorting')], [84, 106])
            for row in rows.values():
                self.assertAlmostEqual(row['full_episode_seconds']['sim_s']['total'], row['requests'] * 28, delta=1e-8)
                self.assertEqual(row['lost_at_end']['n'], row['reached'])
                self.assertEqual(row['held_next20']['n'] + row['unobserved_after_reaching'], row['reached'])
                self.assertEqual(sum(row['strict_by_tolerant'].values()), row['requests'])


if __name__ == '__main__':
    unittest.main()
