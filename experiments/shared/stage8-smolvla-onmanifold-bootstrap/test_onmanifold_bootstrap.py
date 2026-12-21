"""Unit & hygiene tests for Stage 8 SmolVLA On-Manifold Policy-Bootstrapped Repair."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'claude-004'))

from collect_dev_demos import DEV_TASK_NAMES  # noqa: E402
from collect_onmanifold_rollouts import (  # noqa: E402
    ACTION_SOURCE_TAG,
    compute_action_manifold_stats,
)
from replay_and_score_onmanifold import evaluate_stage8_pass_gates  # noqa: E402
from train_onmanifold_bootstrap import (  # noqa: E402
    filter_dev_prefix_anchor_indices,
    parse_repair_specs,
    validate_onmanifold_manifest,
)

PRIVATE_PATTERN = re.compile(r'(/mnt/|/tmp/|/data/|chenqihang|5090-\d+|5090D-\d+)', re.IGNORECASE)


class Stage8OnManifoldBootstrapTests(unittest.TestCase):
    def test_parse_repair_specs(self):
        specs = parse_repair_specs(['D:/pools/P_onmanifold_swap_e1:1', '/abs/pools/P_onmanifold_drop_recov:2'])
        self.assertEqual(len(specs), 2)
        self.assertEqual(specs[0][1], 1)
        self.assertEqual(specs[1][1], 2)
        with self.assertRaises(ValueError):
            parse_repair_specs([])
        with self.assertRaises(ValueError):
            parse_repair_specs(['no_colon_here'])
        with self.assertRaises(ValueError):
            parse_repair_specs(['/pool:0'])

    def test_dev_prefix_anchor_is_episode_local(self):
        tasks = [
            'pick up the alphabet soup and place it in the basket',
            'pick up the bbq sauce and place it in the basket',
            'pick up the butter and place it in the basket',
        ]
        task_idx = np.array([0, 0, 0, 1, 1, 1, 2, 2], dtype=np.int64)
        ep_end = np.array([2, 2, 2, 5, 5, 5, 7, 7], dtype=np.int64)
        indices, dev_ids = filter_dev_prefix_anchor_indices(tasks, task_idx, ep_end, 2)
        self.assertEqual(dev_ids, [0, 1, 2])
        np.testing.assert_array_equal(indices, np.array([0, 1, 3, 4, 6, 7], dtype=np.int64))
        with self.assertRaises(ValueError):
            filter_dev_prefix_anchor_indices(tasks, task_idx, ep_end, 0)

    def test_compute_action_manifold_stats_separates_box_clip_from_smooth(self):
        oracle_like = np.zeros((100, 7), dtype=np.float32)
        oracle_like[:60, 0] = 0.80
        oracle_like[60:, 1] = -0.80
        smooth_like = np.zeros((100, 7), dtype=np.float32)
        smooth_like[:, 0] = 0.25 * np.sin(np.linspace(0, 6.28, 100))
        smooth_like[:, 1] = 0.45 * np.cos(np.linspace(0, 6.28, 100))

        st_oracle = compute_action_manifold_stats([oracle_like])
        st_smooth = compute_action_manifold_stats([smooth_like])
        self.assertGreater(st_oracle['box_clip_080_frac'], 0.9)
        self.assertLess(st_smooth['box_clip_080_frac'], 0.05)
        self.assertEqual(st_smooth['num_episodes'], 1)
        self.assertEqual(st_smooth['total_frames'], 100)

    def test_onmanifold_manifest_validator_guards(self):
        good = {
            'sealed_holdout_touched': False,
            'diagnostic_tasks_touched': False,
            'sealed_prompt_strings_present': False,
            'action_source': ACTION_SOURCE_TAG,
            'episodes': [
                {
                    'task_id': 1,
                    'source_task': DEV_TASK_NAMES[1],
                    'target': 'chocolate_pudding_1',
                    'task': 'pick up the chocolate pudding and place it in the basket',
                    'action_source': ACTION_SOURCE_TAG,
                    'strict_verified': True,
                    'max_other_run': 0,
                }
            ],
        }
        validate_onmanifold_manifest(good)

        bad_source = dict(good, action_source='scripted_oracle')
        with self.assertRaises(ValueError):
            validate_onmanifold_manifest(bad_source)

        bad_collateral = dict(
            good,
            episodes=[dict(good['episodes'][0], max_other_run=3)],
        )
        with self.assertRaises(ValueError):
            validate_onmanifold_manifest(bad_collateral)

        bad_sealed_prompt = dict(
            good,
            episodes=[
                dict(
                    good['episodes'][0],
                    target='tomato_sauce_1',
                    task='pick up the tomato sauce and place it in the basket',
                )
            ],
        )
        with self.assertRaises(ValueError):
            validate_onmanifold_manifest(bad_sealed_prompt)

        bad_diag_task = dict(
            good,
            episodes=[dict(good['episodes'][0], task_id=3)],
        )
        with self.assertRaises(ValueError):
            validate_onmanifold_manifest(bad_diag_task)

    def test_dual_pass_gate_evaluator(self):
        base_s5 = {'overall': {'strict': 35}, 'by_cell': {'original_A': {'strict': 34}}, 'by_slot': {'Slot_B': {'first_grasp_correct': 11}}}
        r0_s5 = {'overall': {'strict': 37}, 'by_cell': {'original_A': {'strict': 35}}, 'by_slot': {'Slot_B': {'first_grasp_correct': 10}}}
        base_c48 = {'E1': {'all': {'strict': 17, 'relaxed': 26}}, 'E4-static': {'all': {'regrasp': 13, 'strict': 9, 'other_run3': 17}}}
        r0_c48 = {'E1': {'all': {'strict': 25, 'relaxed': 29}}, 'E4-static': {'all': {'regrasp': 16, 'strict': 9, 'other_run3': 17}}}

        # Passing joint candidate
        cand_clean = {'overall': {'sr': 0.8054}}
        cand_s5 = {'overall': {'strict': 36}, 'by_cell': {'original_A': {'strict': 33}}, 'by_slot': {'Slot_B': {'first_grasp_correct': 15}}}
        cand_c48 = {'E1': {'all': {'strict': 28, 'relaxed': 32}}, 'E4-static': {'all': {'regrasp': 22, 'strict': 14, 'other_run3': 9}}}
        res = evaluate_stage8_pass_gates(
            'onmanifold_joint_swap_drop_12p5', cand_clean, 0.8378, 0.8270,
            cand_s5, cand_c48, base_c48, r0_c48, base_s5, r0_s5,
        )
        self.assertTrue(res['clean_gate_pass'])
        self.assertTrue(res['e0_no_collapse'])
        self.assertTrue(res['joint_net_gain'])
        self.assertTrue(res['dual_stage9_gate_pass'])

        # Clean-failing arm should fail dual gate even with high repair
        bad_clean = {'overall': {'sr': 0.7514}}
        res_fail = evaluate_stage8_pass_gates(
            'onmanifold_drop_12p5', bad_clean, 0.8378, 0.8270,
            cand_s5, cand_c48, base_c48, r0_c48, base_s5, r0_s5,
        )
        self.assertFalse(res_fail['clean_gate_pass'])
        self.assertFalse(res_fail['dual_stage9_gate_pass'])

    def test_privacy_and_published_artifacts_hygiene(self):
        prereg = SHARED / '2026-12-21-stage8-smolvla-onmanifold-bootstrap.md'
        if prereg.is_file():
            self.assertIsNone(PRIVATE_PATTERN.search(prereg.read_text(encoding='utf-8')))

        for p in HERE.glob('*'):
            if p.is_file() and p.suffix in ('.py', '.md', '.json', '.csv'):
                self.assertLess(p.stat().st_size, 5 * 1024 * 1024, p.name)
                if p.name != 'test_onmanifold_bootstrap.py':
                    self.assertIsNone(PRIVATE_PATTERN.search(p.read_text(encoding='utf-8')), p.name)

        sp = HERE / 'summary.json'
        if not sp.is_file():
            return
        doc = json.loads(sp.read_bytes())
        self.assertTrue(doc['accepted'])
        self.assertFalse(doc['sealed_holdout_touched'])
        self.assertFalse(doc['sealed_prompt_strings_present'])
        self.assertEqual(doc['sealed_holdout_tasks'], [7, 8, 9])
        for name in (
            'summary.json',
            'bootstrap_collection_summary.json',
            'onmanifold_clean_retention.csv',
            'onmanifold_e0_160.csv',
            'onmanifold_core48.csv',
        ):
            self.assertTrue((HERE / name).is_file(), name)


if __name__ == '__main__':
    unittest.main()
