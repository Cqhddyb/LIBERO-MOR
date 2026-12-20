"""Unit & hygiene tests for claude-004 Stage 8 clean-safe modality-aligned & expert-isolated repair study."""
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

from collect_clean_safe_demos import (  # noqa: E402
    is_sealed_prompt_or_target,
    trim_or_concat_prefix,
)
from collect_dev_demos import DEV_TASK_NAMES  # noqa: E402
from train_stage8_clean_safe import (  # noqa: E402
    DEV_CLEAN_TASK_STRINGS,
    SEALED_TASK_STRINGS,
    apply_expert_only_freeze,
    filter_dev_clean_anchor_indices,
    is_expert_parameter_name,
    validate_clean_safe_manifest,
)

PRIVATE_PATTERN = re.compile(r'(/mnt/|/tmp/|/data/|chenqihang|5090-\d+|5090D-\d+)', re.IGNORECASE)


class _DummyParam:
    def __init__(self, n: int):
        self._n = n
        self.requires_grad = True

    def numel(self) -> int:
        return self._n


class Claude004Tests(unittest.TestCase):
    def test_sealed_prompt_and_target_filter(self):
        self.assertTrue(is_sealed_prompt_or_target('pick up the salad dressing and place it in the basket'))
        self.assertTrue(is_sealed_prompt_or_target('pick up the tomato sauce and place it in the basket'))
        self.assertTrue(is_sealed_prompt_or_target('pick up the orange juice and place it in the basket'))
        self.assertTrue(is_sealed_prompt_or_target('pick up the butter and place it in the basket', 'tomato_sauce_1'))
        self.assertFalse(is_sealed_prompt_or_target('pick up the alphabet soup and place it in the basket', 'alphabet_soup_1'))
        self.assertFalse(is_sealed_prompt_or_target('pick up the bbq sauce and place it in the basket', 'bbq_sauce_1'))
        self.assertFalse(is_sealed_prompt_or_target('pick up the chocolate pudding and place it in the basket', 'chocolate_pudding_1'))

    def test_full_prefix_concatenation(self):
        pre = {
            'image': np.zeros((110, 4, 4, 3), dtype=np.uint8),
            'image2': np.ones((110, 4, 4, 3), dtype=np.uint8),
            'state': np.zeros((110, 8), dtype=np.float32),
            'action': np.full((110, 7), 0.25, dtype=np.float32),
        }
        rec = {
            'image': np.full((190, 4, 4, 3), 2, dtype=np.uint8),
            'image2': np.full((190, 4, 4, 3), 3, dtype=np.uint8),
            'state': np.ones((190, 8), dtype=np.float32),
            'action': np.full((190, 7), -0.5, dtype=np.float32),
            'settled_frames': 10,
        }
        merged = trim_or_concat_prefix(pre, rec)
        self.assertTrue(merged['ok'])
        self.assertEqual(merged['prefix_frames'], 110)
        self.assertEqual(merged['recovery_frames'], 190)
        self.assertEqual(merged['settled_frames'], 10)
        self.assertEqual(merged['action'].shape, (300, 7))
        self.assertAlmostEqual(float(merged['action'][0, 0]), 0.25)
        self.assertAlmostEqual(float(merged['action'][110, 0]), -0.5)

    def test_dev_clean_anchor_filter(self):
        tasks = sorted(DEV_CLEAN_TASK_STRINGS) + [f'other task {i}' for i in range(34)] + sorted(SEALED_TASK_STRINGS)
        task_idx = np.repeat(np.arange(40, dtype=np.int32), 2)
        idxs, dev_ids = filter_dev_clean_anchor_indices(tasks, task_idx)
        self.assertEqual(len(dev_ids), 3)
        self.assertEqual(len(idxs), 6)
        for did in dev_ids:
            self.assertIn(tasks[did], DEV_CLEAN_TASK_STRINGS)
            self.assertNotIn(tasks[did], SEALED_TASK_STRINGS)

    def test_clean_safe_manifest_validator(self):
        good = {
            'sealed_holdout_touched': False,
            'diagnostic_tasks_touched': False,
            'sealed_prompt_strings_present': False,
            'episodes': [
                {
                    'task_id': 0,
                    'source_task': DEV_TASK_NAMES[0],
                    'target': 'alphabet_soup_1',
                    'task': 'pick up the alphabet soup and place it in the basket',
                },
                {
                    'task_id': 1,
                    'source_task': DEV_TASK_NAMES[1],
                    'target': 'chocolate_pudding_1',
                    'task': 'pick up the chocolate pudding and place it in the basket',
                },
            ],
        }
        validate_clean_safe_manifest(good)
        bad_prompt = dict(
            good,
            episodes=[
                {
                    'task_id': 0,
                    'source_task': DEV_TASK_NAMES[0],
                    'target': 'salad_dressing_1',
                    'task': 'pick up the salad dressing and place it in the basket',
                }
            ],
        )
        with self.assertRaises(ValueError):
            validate_clean_safe_manifest(bad_prompt)

    def test_expert_only_parameter_isolation(self):
        params = [
            ('model.vlm_with_expert.vlm.layers.0.weight', _DummyParam(300)),
            ('model.state_proj.weight', _DummyParam(30)),
            ('model.vlm_with_expert.lm_expert.layers.0.weight', _DummyParam(100)),
            ('model.action_in_proj.weight', _DummyParam(10)),
            ('model.action_out_proj.weight', _DummyParam(10)),
            ('model.action_time_mlp_in.weight', _DummyParam(20)),
            ('model.action_time_mlp_out.weight', _DummyParam(15)),
        ]
        self.assertFalse(is_expert_parameter_name('model.vlm_with_expert.vlm.layers.0.weight'))
        self.assertFalse(is_expert_parameter_name('model.state_proj.weight'))
        self.assertTrue(is_expert_parameter_name('model.vlm_with_expert.lm_expert.layers.0.weight'))
        kept, frozen = apply_expert_only_freeze(params)
        self.assertEqual(kept, 155)
        self.assertEqual(frozen, 330)
        self.assertFalse(params[0][1].requires_grad)
        self.assertFalse(params[1][1].requires_grad)
        self.assertTrue(params[2][1].requires_grad)

    def test_published_artifacts_when_present(self):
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
            'demo_collection_summary.json',
            'claude004_e0_160.csv',
            'claude004_core48.csv',
            'claude004_clean_retention.csv',
        ):
            p = HERE / name
            self.assertTrue(p.is_file(), name)
            self.assertLess(p.stat().st_size, 5 * 1024 * 1024, name)
            self.assertIsNone(PRIVATE_PATTERN.search(p.read_text(encoding='utf-8')), name)


if __name__ == '__main__':
    unittest.main()
