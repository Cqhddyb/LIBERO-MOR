"""Coverage, prompt guards, partitioning, and no pass-by-omission."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scoped_eval as ev


class ScopedTest(unittest.TestCase):
    def test_positive_scope(self):
        n = Counter()
        for t in range(3, 7):
            for i in range(10):
                name, rows, cells, refs = ev.scope(ev.SHARED / 'codex-004', t, i)
                self.assertEqual(list(rows), list(cells))
                for key in cells:
                    self.assertIn((name, i, key.split('_')[0]), refs)
                    self.assertNotIn(rows[key]['instruction'], ev.SEALED_TASK_STRINGS)
                    if t == 3:
                        self.assertTrue(key.endswith('_A'))
                    n.update(ev.FULL.keys() if i < 3 else ['E0'])
        self.assertEqual(n, ev.PARTIAL)
        self.assertEqual(sum(ev.FULL.values()) - sum(n.values()), 32)
        for t in (0, 1, 2, 7, 8, 9):
            with self.assertRaises(ValueError):
                ev.allowed_cells(t, 0)

    def test_partitions_do_not_duplicate(self):
        groups = [key for p in range(4) for key in ev.shard(p)]
        self.assertEqual(len(groups), 40)
        self.assertEqual(sorted(groups), sorted(ev.shard(None)))
        with self.assertRaises(ValueError):
            ev.shard(4)

    def test_even_perfect_observed_result_is_not_a_pass(self):
        score = dict(strict=True, relaxed=True, other_run3=False, followed=False, strict20=None,
                     first_grasp_correct=True, regrasp=True)
        groups = [dict(arm='prefix_test', weights_sha256='pin', horizon=10, task_id=t, init=i,
                       cells=[dict(cell=c, arms={p: {'score': score} for p in (ev.FULL if i < 3 else ['E0'])})
                              for c in ev.allowed_cells(t, i)]) for t in ev.TASKS for i in range(10)]
        result = ev.summarize(groups, 'prefix_test', 'pin')
        self.assertIsNone(result['formal_gate'])
        self.assertEqual(result['e0_original_a_strict'], 40)
        self.assertEqual(result['probes']['E4-static']['withheld'], 6)
        for bad in (groups[:-1], groups + groups[:1]):
            with self.assertRaises(ValueError):
                ev.summarize(bad, 'prefix_test', 'pin')

    def test_unscoped_entry_rejected(self):
        from eval_stage8_smolvla import run_diagnostic_mode
        from replay_and_score_stage8 import replay_arm_group
        from types import SimpleNamespace
        with self.assertRaises(ValueError):
            run_diagnostic_mode(SimpleNamespace(arm='prefix_test'))
        with self.assertRaises(ValueError):
            replay_arm_group(('.', 'prefix_test', 3, 0))
