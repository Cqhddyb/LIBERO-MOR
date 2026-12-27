from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import ood_exposure_provenance_gate as gate  # noqa: E402


class ExposureProvenanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(json.dumps({
            "schema_version": "vla-diag-manifest-v2",
            "benchmark": {
                "name": "fixture",
                "artifact_type": "evaluation_specification",
                "contains_rollouts": False,
                "held_out_ood_ops": ["compression"],
            },
            "entries": [
                {"suite": "libero_spatial", "task_id": 0, "held_out_ood": True,
                 "perturbation": {"type": "compression"}},
                {"suite": "libero_spatial", "task_id": 0, "held_out_ood": False,
                 "perturbation": {"type": "s0"}},
            ],
        }), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    @staticmethod
    def _ledger() -> dict:
        example = gate.digest("synthetic-input")
        return {
            "schema": "vla-diag-exposure-ledger-v1",
            "models": [{
                "model_id": "fixture-model",
                "exposures": [
                    {"scope": "object_identity", "entity_id": "apple", "status": "seen",
                     "verification": "audited", "evidence": [{"kind": "manifest", "uri": "e://seen", "sha256": example}]},
                    {"scope": "object_identity", "entity_id": "cup", "status": "unseen",
                     "verification": "audited", "evidence": [{"kind": "audit", "uri": "e://unseen", "sha256": example}]},
                ],
            }],
        }

    @staticmethod
    def _pairs() -> list[dict]:
        return [{
            "pair_id": "pair-0",
            "clean_eval_id": "clean-0",
            "ood_eval_id": "ood-0",
            "seen_entity_id": "apple",
            "unseen_entity_id": "cup",
            "action_structure_id": "pick-place-v1",
            "geometry_hash": gate.digest("synthetic-geometry"),
            "same_task_geometry": True,
            "same_init_seed": True,
            "same_budget": True,
            "condition_hidden_from_policy": True,
        }]

    def test_current_style_operator_ood_is_not_object_exposure_proof(self):
        audit = gate.build_audit(manifest_path=self.manifest)
        self.assertEqual(audit["status"], "blocked_missing_exposure_provenance")
        self.assertTrue(audit["claims"]["held_out_operator_claim_allowed"])
        self.assertFalse(audit["claims"]["object_identity_unseen_claim_allowed"])
        self.assertFalse(audit["claims"]["architecture_vs_exposure_conclusion_allowed"])
        self.assertTrue(gate.validate_audit(audit))

    def test_declarations_do_not_authenticate_provenance(self):
        audit = gate.build_audit(
            manifest_path=self.manifest,
            exposure_ledger=self._ledger(),
            matched_pairs=self._pairs(),
        )
        self.assertEqual(audit["status"], "blocked_missing_exposure_provenance")
        self.assertTrue(gate.validate_audit(audit))
        self.assertFalse(audit["claims"]["object_identity_unseen_claim_allowed"])
        self.assertFalse(audit["claims"]["architecture_vs_exposure_conclusion_allowed"])

    def test_unverified_ledger_is_rejected(self):
        ledger = self._ledger()
        ledger["models"][0]["exposures"][1]["verification"] = "declared"
        with self.assertRaises(gate.ExposureGateError):
            gate.validate_exposure_ledger(ledger)

    def test_matched_pair_must_preserve_budget(self):
        pair = self._pairs()[0]
        pair["same_budget"] = False
        with self.assertRaises(gate.ExposureGateError):
            gate.validate_matched_pairs([pair])

    def test_sealed_task_is_rejected(self):
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        manifest["entries"][0]["suite"] = "libero_object"
        manifest["entries"][0]["task_id"] = 7
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(gate.ExposureGateError):
            gate.build_audit(manifest_path=self.manifest)

    def test_duplicate_exposure_records_are_rejected(self):
        ledger = self._ledger()
        ledger["models"][0]["exposures"].append(ledger["models"][0]["exposures"][0].copy())
        with self.assertRaises(gate.ExposureGateError):
            gate.validate_exposure_ledger(ledger)


if __name__ == "__main__":
    unittest.main()
