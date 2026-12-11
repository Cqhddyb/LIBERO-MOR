from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "test_calibration_subset_runtime", ROOT / "scripts" / "generate_calibration_subset.py"
)
if spec is None or spec.loader is None:
    raise ImportError("could not load calibration subset generator")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class CalibrationSubsetTest(unittest.TestCase):
    def test_default_subset_has_exact_requested_cartesian_coverage(self) -> None:
        path = ROOT / "benchmark_manifest.json"
        raw = path.read_bytes()
        subset = module.build_subset(
            json.loads(raw), manifest_sha256=hashlib.sha256(raw).hexdigest()
        )
        self.assertEqual(len(subset["tasks"]), 12)
        self.assertEqual(len(subset["variant_ids"]), 972)
        self.assertEqual(len(subset["clean_pairing_keys"]), 36)
        self.assertEqual(subset["statistics"]["total_rollouts_per_policy"], 1008)
        self.assertEqual(set(subset["statistics"]["by_suite"].values()), {243})


if __name__ == "__main__":
    unittest.main()
