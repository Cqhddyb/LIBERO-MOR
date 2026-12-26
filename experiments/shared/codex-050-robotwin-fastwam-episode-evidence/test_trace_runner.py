"""Tests for the evaluator-neutral FastWAM episode trace recorder."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from trace_runner import TraceRecorder, digest, summarize


class TraceRunnerTest(unittest.TestCase):
    def test_summary_is_json_safe_and_hashes_arrays(self):
        value = {"rgb": np.arange(12, dtype=np.uint8).reshape(3, 4), "q": [1, 2]}
        summary = summarize(value)
        encoded = json.dumps(summary, sort_keys=True)
        self.assertIn("sha256", encoded)
        self.assertEqual(summary["kind"], "mapping")

    def test_trace_records_actions_rpc_and_receipt_hash(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "trace.json"
            recorder = TraceRecorder(path, {"task": "lift_pot", "seed": 100000})
            recorder.observation({"q": np.zeros(3, dtype=np.float32)}, elapsed_s=0.01)
            recorder.rpc("get_action", elapsed_s=0.02, result=np.ones((2, 14), dtype=np.float32))
            recorder.action(np.arange(14, dtype=np.float32), (np.arange(14), "qpos"),
                            {}, elapsed_s=0.001, result=None)
            payload = recorder.write()
            self.assertTrue(path.is_file())
            self.assertEqual(payload["trace_sha256"], digest({k: v for k, v in payload.items() if k != "trace_sha256"}))
            self.assertEqual(payload["event_counts"], {
                "executed_action": 1,
                "observation": 1,
                "policy_rpc": 1,
            })
            self.assertEqual(payload["events"][2]["action"], list(range(14)))


if __name__ == "__main__":
    unittest.main()
