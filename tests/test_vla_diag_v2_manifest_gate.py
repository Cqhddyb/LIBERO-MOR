import importlib.util
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "verify_vla_diag_v2_manifests.py"
SPEC = importlib.util.spec_from_file_location("vla_diag_v2_manifest_gate_test", SOURCE)
if SPEC is None or SPEC.loader is None:
    raise ImportError(SOURCE)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


class VlaDiagV2ManifestGateTest(unittest.TestCase):
    def test_checked_in_pair_is_sealed_and_score_free(self):
        receipt = gate.build_receipt()
        gate.validate_receipt(receipt)
        self.assertEqual(receipt["core"]["tasks"], 37)
        self.assertEqual(receipt["ood_l3c"]["tasks"], 37)
        self.assertGreater(receipt["core"]["s0_variants"], 0)
        self.assertGreater(receipt["ood_l3c"]["s0_variants"], 0)
        self.assertEqual(receipt["physical_trials"], 0)
        self.assertEqual(receipt["model_scores"], 0)

    def test_receipt_rejects_sealed_task_claim(self):
        receipt = gate.build_receipt()
        receipt["core"]["sealed_task_ids_present"] = [7]
        with self.assertRaises(ValueError):
            gate.validate_receipt(receipt)


if __name__ == "__main__":
    unittest.main()
