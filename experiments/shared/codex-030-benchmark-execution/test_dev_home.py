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


class WaitTest(unittest.TestCase):
    @staticmethod
    def timed():
        data = fixture()
        for g in data:
            for item in g['layouts'].values():
                item['timing'] = dict(wait_status='drift', wait_drift_mm=80.0, wait_xy_mm=0.2,
                                      post_status='pass', post_drift_mm=0.05, post_xy_mm=0.01,
                                      initial_min_floor_contact_mm=-12, handover_hash=item['starts'][0])
        return data

    def test_post_wait_not_post_diagnostic_state(self):
        from dev_home_wait import summarize_wait
        data = self.timed()
        report = summarize_wait(data)
        self.assertEqual(report['windows']['post_pass'], 180)
        self.assertEqual(report['schema'], 'dev-home-wait-v2')
        data[0]['layouts']['original']['timing']['handover_hash'] = '9' * 64
        with self.assertRaises(ValueError):
            summarize_wait(data)

    def test_drift_stays_drift(self):
        from dev_home_wait import timing_verdict
        info = self.timed()[0]['layouts']['original']['timing']
        self.assertEqual(timing_verdict(dict(info, post_drift_mm=10.0)), 'pass')
        self.assertEqual(timing_verdict(dict(info, wait_xy_mm=10.1)), 'drift')
        self.assertEqual(timing_verdict(dict(info, post_drift_mm=10.1, post_status='drift')), 'drift')
        self.assertEqual(timing_verdict(dict(info, post_status='contact')), 'contact')
        for bad in [dict(wait_status='pass'), dict(post_drift_mm=10.1), dict(wait_status='drift|goal'),
                    dict(post_drift_mm=float('nan')), dict(post_xy_mm=1.0)]:
            with self.assertRaises(ValueError):
                timing_verdict(dict(info, **bad))

    def test_published_dual_window_grid(self):
        import json
        from dev_home_wait import check_wait
        raw = h.pinned(h.HERE / 'dev_home_wait.json',
                       '7d547de1291b680330d8a2e95eb27f8ff9ebb52fc0fb72efac0a7e2c500d139e')
        report = check_wait(json.loads(raw))
        self.assertEqual(report['windows']['post_pass'], 180)
        self.assertEqual(report['windows']['negative_floor_distance'], 180)
        self.assertTrue(report['minimum_pair_count_met'])
        self.assertFalse(report['policy_evaluated'] or report['training_authorized'])
        for t in range(3):
            for split, keys in h.SPLITS.items():
                r = report['counts'][f'{t}:{split}']
                self.assertEqual(r['eligible'], list(keys))
                self.assertEqual((r['attempted'], r['followed'], r['strict20']), (4 * len(keys),) * 3)
