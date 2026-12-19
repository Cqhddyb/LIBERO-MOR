"""Unit tests for claude-003 Stage 8 holdout sealing, split isolation, equal-budget math, and privacy hygiene."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from collect_dev_demos import DEV_TASK_NAMES, assert_dev_only, quat2axisangle  # noqa: E402
from eval_stage8_smolvla import (  # noqa: E402
    SEALED_SOURCE_TASKS,
    assert_clean_task_unsealed,
    assert_diagnostic_scope,
)
from replay_and_score_stage8 import summarize_arm  # noqa: E402
from train_stage8_smolvla import (  # noqa: E402
    SEALED_TASK_STRINGS,
    cosine_lr,
    filter_unsealed_task_indices,
    validate_repair_manifest,
)

PRIVATE_PATTERN = re.compile(r'(/mnt/|/tmp/|/data/|chenqihang|5090-\d+|5090D-\d+)', re.IGNORECASE)


class Claude003Tests(unittest.TestCase):
    def test_dev_demo_collection_strict_isolation(self):
        for tid, name in zip((0, 1, 2), DEV_TASK_NAMES, strict=True):
            assert_dev_only(tid, name)
        for bad in (3, 4, 5, 6, 7, 8, 9):
            with self.assertRaises(ValueError):
                assert_dev_only(bad)
        with self.assertRaises(ValueError):
            assert_dev_only(0, 'pick_up_the_orange_juice_and_place_it_in_the_basket')

    def test_clean_replay_excludes_exact_three_sealed_tasks(self):
        tasks = [f'other task {i}' for i in range(37)] + sorted(SEALED_TASK_STRINGS)
        task_idx = np.arange(40, dtype=np.int32)
        allowed, sealed_ids, active = filter_unsealed_task_indices(tasks, task_idx)
        self.assertEqual(len(sealed_ids), 3)
        self.assertEqual(len(active), 37)
        self.assertEqual(len(allowed), 37)
        for t in active:
            self.assertNotIn(t.lower(), SEALED_TASK_STRINGS)

    def test_repair_manifest_validator(self):
        good = {
            'sealed_holdout_touched': False,
            'diagnostic_tasks_touched': False,
            'episodes': [
                {'task_id': 0, 'source_task': DEV_TASK_NAMES[0], 'task': 'pick up the salad dressing and place it in the basket'},
                {'task_id': 2, 'source_task': DEV_TASK_NAMES[2], 'task': 'pick up the tomato sauce and place it in the basket'},
            ],
        }
        validate_repair_manifest(good)
        bad_diag = dict(good, episodes=[{'task_id': 3, 'source_task': 'pick_up_the_chocolate_pudding_and_place_it_in_the_basket'}])
        with self.assertRaises(ValueError):
            validate_repair_manifest(bad_diag)
        bad_sealed = dict(good, episodes=[{'task_id': 7, 'source_task': 'pick_up_the_orange_juice_and_place_it_in_the_basket'}])
        with self.assertRaises(ValueError):
            validate_repair_manifest(bad_sealed)

    def test_eval_holdout_guards(self):
        for s in (7, 8, 9):
            with self.assertRaises(ValueError):
                assert_diagnostic_scope(s, 0)
        for sname in SEALED_SOURCE_TASKS:
            with self.assertRaises(ValueError):
                assert_clean_task_unsealed('libero_object', sname)
        assert_clean_task_unsealed('libero_object', DEV_TASK_NAMES[0])
        assert_clean_task_unsealed('libero_spatial', 'some_spatial_task')
        assert_diagnostic_scope(3, 0)

    def test_lr_schedule_and_quat(self):
        self.assertAlmostEqual(cosine_lr(0, 2000, 200, 1.5e-5, 1.5e-6), 1.5e-5 / 200.0)
        self.assertAlmostEqual(cosine_lr(199, 2000, 200, 1.5e-5, 1.5e-6), 1.5e-5)
        self.assertAlmostEqual(cosine_lr(2000, 2000, 200, 1.5e-5, 1.5e-6), 1.5e-6)
        self.assertEqual(float(np.abs(quat2axisangle(np.array([0.0, 0.0, 0.0, 1.0]))).max()), 0.0)

    def test_replay_and_score_stage8_summarizer(self):
        base_score = {
            'near_first': 10, 'touch_first': 20, 'grasp_first': 30, 'lift_first': 40,
            'carry_first': 50, 'inside_first': 60, 'strict_first': 70, 'relaxed_first': 70,
            'strict': True, 'relaxed': True, 'relaxed_only': False, 'followed': True,
            'inside20': True, 'strict20': True, 'relaxed20': True,
            'any_later_strict_loss': False, 'outside_after_strict': False, 'endpoint_strict_loss': False,
            'other_total3': False, 'other_run3': False, 'basket_only_steps': 0,
            'first_grasp': 'A', 'first_grasp_t': 30, 'first_grasp_correct': True,
            'other_candidate_grasp_ever': False, 'regrasp': True, 'relift': True,
        }
        cells_def = (
            ('original_A', 'Slot_A', 'A'),
            ('original_B', 'Slot_B', 'B'),
            ('swapped_A', 'Slot_B', 'A'),
            ('swapped_B', 'Slot_A', 'B'),
        )
        groups = []
        for t_id in (3, 4, 5, 6):
            for init_idx in range(10):
                cells = []
                for cell_name, slot, fg in cells_def:
                    sc = dict(base_score, first_grasp=fg)
                    arms = {
                        'E0': {
                            'first_grasp': fg,
                            'first_chunk_sent': f'{cell_name}_chunk',
                            'oracle_reference': 'pass',
                            'confirmed': None,
                            'score': sc,
                        }
                    }
                    if init_idx <= 2:
                        arms['E1'] = dict(arms['E0'])
                        arms['E4-static'] = dict(arms['E0'], confirmed=True)
                    cells.append({'cell': cell_name, 'slot': slot, 'target': fg, 'A': 'A', 'B': 'B', 'arms': arms})
                groups.append({
                    'task_id': t_id,
                    'init': init_idx,
                    'quartet_e0': {'pattern': 'true_selected_target', 'all_correct': True},
                    'cells': cells,
                })
        s5, c48 = summarize_arm(groups)
        self.assertEqual(s5['overall']['n'], 160)
        self.assertEqual(s5['overall']['strict'], 160)
        self.assertEqual(s5['quartets']['patterns']['true_selected_target'], 40)
        self.assertEqual(c48['E4-static']['all']['n'], 48)
        self.assertEqual(c48['E4-static']['all']['regrasp'], 48)
        self.assertEqual(c48['E4-static']['all_default_witness']['n'], 48)

    def test_published_artifacts_when_present(self):
        sp = HERE / 'summary.json'
        if not sp.is_file():
            return
        doc = json.loads(sp.read_bytes())
        self.assertTrue(doc['accepted'])
        self.assertFalse(doc['sealed_holdout_touched'])
        self.assertEqual(doc['sealed_holdout_tasks'], [7, 8, 9])
        for name in ('summary.json', 'demo_collection_summary.json', 'stage8_e0_160.csv', 'stage8_core48.csv', 'stage8_clean_retention.csv'):
            p = HERE / name
            self.assertTrue(p.is_file(), name)
            self.assertLess(p.stat().st_size, 5 * 1024 * 1024, name)
            self.assertIsNone(PRIVATE_PATTERN.search(p.read_text(encoding='utf-8')), name)


if __name__ == '__main__':
    unittest.main()
