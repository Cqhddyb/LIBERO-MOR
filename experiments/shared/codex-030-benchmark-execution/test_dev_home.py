"""Fail closed on scope drift, split leakage and incomplete physical observations."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_home as h


def fixture():
    def layout(k):
        return dict(verdict='pass', starts=[f'{k:064x}'] * 2,
                    cells={a: [a, 68, 90, 145, 27, True, True, False, False, None] for a in 'AB'})
    return [dict(task=t, init=i, source=d,
                 layouts={s: layout(t * 100 + i * 2 + j) for j, s in enumerate(h.LAYOUTS)})
            for (t, i), d in h.grid().items()]


class HomeTest(unittest.TestCase):
    def test_allowed_sources_only(self):
        for t in (-1, 3, 4, 7, 8, 9, False, '1'):
            with self.assertRaises(ValueError):
                h.source(t)
        keys = h.grid()
        self.assertEqual(len(set(keys.values())), 90)
        self.assertEqual(set(keys), {(t, i) for t in range(3) for i in range(20, 50)})

    def test_no_replacements_or_unmatched_initial_states(self):
        data = fixture()
        for broken in [data[1:], data + [data[0]]]:
            with self.assertRaises(ValueError):
                h.summarize(broken)
        sample = data[0]['layouts']['swapped']
        sample['starts'][1] = data[1]['layouts']['swapped']['starts'][1]
        with self.assertRaises(ValueError):
            h.summarize(data)
        sample['starts'][0] = sample['starts'][1]
        with self.assertRaises(ValueError):
            h.summarize(data)

    def test_all_cells_required_not_just_first_choice(self):
        data = fixture()
        self.assertTrue(h.summarize(data)['minimum_pair_count_met'])
        for g in data[:13]:
            g['layouts']['swapped']['cells']['B'][7] = True
        out = h.summarize(data)
        self.assertFalse(out['minimum_pair_count_met'])
        r = out['counts']['0:train_pool']
        self.assertEqual((r['n'], len(r['eligible']), r['flags']['other_run3']), (20, 7, 13))
        self.assertEqual(len(out['counts']['0:validation_pool']['eligible']), 10)
        data[0]['layouts']['swapped']['cells'].pop('A')
        with self.assertRaises(ValueError):
            h.summarize(data)

    def test_follow_up_and_layout_exclusions(self):
        data = fixture()
        data[0]['layouts']['original'] = dict(verdict='contact|drift')
        cell = data[1]['layouts']['original']['cells']['B']
        cell[-2:] = [True, False]
        r = h.summarize(data)['counts']['0:train_pool']
        self.assertEqual((len(r['eligible']), r['rejected_layouts'], r['attempted']), (19, 1, 78))
        self.assertEqual((r['strict20'], r['followed']), (0, 1))
        for index, bad in [(-1, None), (2, 47), (3, 236), (5, False)]:
            broken = cell.copy()
            broken[index] = bad
            with self.assertRaises(ValueError):
                h.reasons(broken, 'B')
