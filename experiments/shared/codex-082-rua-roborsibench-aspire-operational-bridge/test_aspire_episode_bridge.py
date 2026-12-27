from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import aspire_episode_bridge as bridge  # noqa: E402


class OperationalBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "run"
        self.root.mkdir()
        (self.root / "plan.json").write_text("{}\n", encoding="utf-8")
        (self.root / "report.json").write_text("{}\n", encoding="utf-8")
        (self.root / "model-usage.json").write_text("{}\n", encoding="utf-8")
        (self.root / "frozen-manifest.sha256").write_text("fixture\n", encoding="utf-8")
        (self.root / "run.json").write_text("{}\n", encoding="utf-8")
        (self.root / "receipt.json").write_text("{}\n", encoding="utf-8")
        (self.root / "events.json").write_text("[]\n", encoding="utf-8")
        (self.root / "trace.json").write_text("[]\n", encoding="utf-8")
        self.host = self.root / "vla_diag"
        self.host.mkdir()
        for name in ("trajectory.bin", "checker.json", "manifest.json", "replay.json"):
            (self.host / name).write_text("fixture\n", encoding="utf-8")
        self.policy_root = Path(self.tmp.name) / "policy"
        self.policy_root.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _condition(self, condition_id: str, *, hidden: bool, pair: str = "pair-0", seed: int = 0) -> Path:
        path = self.host / "condition.json"
        path.write_text(json.dumps({
            "condition_id": condition_id,
            "condition_hidden_from_policy": hidden,
            "paired_clean_id": pair,
            "seed": seed,
            "receipt_sha256": "condition-fixture",
        }), encoding="utf-8")
        return path

    def _preflight(self) -> dict:
        return {
            "status": "passed",
            "policy_root": str(self.policy_root),
            "sealed_holdout_touched": False,
            "official_upstream": {"observed_commit": bridge.EXPECTED_UPSTREAM},
            "score_boundary": dict(bridge.preflight.SCORE_BOUNDARY),
            "receipt_sha256": "preflight-fixture",
        }

    @staticmethod
    def _health() -> dict:
        return {
            "status": "healthy",
            "health_check_performed": True,
            "receipt_sha256": "health-fixture",
        }

    def _docs_conformance(self) -> dict:
        body = {
            "protocol": bridge.docs_conformance.PROTOCOL,
            "experiment": bridge.docs_conformance.EXPERIMENT,
            "adapter_revision": bridge.docs_conformance.ADAPTER_REVISION,
            "documentation": bridge.docs_conformance.DOC_URL,
            "policy_root": str(self.policy_root),
            "official_upstream": {"observed_commit": bridge.EXPECTED_UPSTREAM},
            "preflight": {},
            "layout": {},
            "ports": {},
            "service_boundary": {},
            "lifecycle": {},
            "bundle_manifest": {},
            "score_boundary": dict(bridge.docs_conformance.SCORE_BOUNDARY),
            "sealed_holdout_touched": False,
            "status": "passed",
            "errors": [],
            "warnings": [],
        }
        body["receipt_sha256"] = bridge.docs_conformance.digest(body)
        return body

    def _build(self, *, condition_id: str = "clean", hidden: bool = False, phase: str = "exam") -> dict:
        condition = self._condition(condition_id, hidden=hidden)
        spec = bridge.EpisodeSpec(
            protocol="direct",
            phase=phase,
            scene="supermarket",
            target="A1",
            seed=0,
            condition_id=condition_id,
            condition_hidden_from_policy=hidden,
            paired_clean_id="pair-0",
        )
        return bridge.build_episode_receipt(
            spec,
            run_root=self.root,
            condition_receipt=condition,
            trajectory=self.host / "trajectory.bin",
            checker=self.host / "checker.json",
            manifest=self.host / "manifest.json",
            replay=self.host / "replay.json",
            preflight_receipt=self._preflight(),
            service_health_receipt=self._health(),
            docs_conformance_receipt=self._docs_conformance(),
        )


    def test_missing_docs_conformance_receipt_blocks_closed(self):
        condition = self._condition("clean", hidden=False)
        spec = bridge.EpisodeSpec(
            protocol="direct", phase="exam", scene="supermarket", target="A1",
            seed=0, condition_id="clean", condition_hidden_from_policy=False,
            paired_clean_id="pair-0",
        )
        receipt = bridge.build_episode_receipt(
            spec,
            run_root=self.root,
            condition_receipt=condition,
            trajectory=self.host / "trajectory.bin",
            checker=self.host / "checker.json",
            manifest=self.host / "manifest.json",
            replay=self.host / "replay.json",
            preflight_receipt=self._preflight(),
            service_health_receipt=self._health(),
        )
        self.assertEqual(receipt["status"], "blocked")
        self.assertIn("Codex 086", " ".join(receipt["blocking_reasons"]))
        self.assertTrue(bridge.validate_receipt(receipt))

    def test_clean_exam_is_ready_without_importing_official_score(self):
        receipt = self._build()
        self.assertEqual(receipt["status"], "ready_for_independent_checker")
        self.assertTrue(receipt["admission"]["ready_for_independent_checker"])
        self.assertFalse(receipt["admission"]["score_eligible"])
        self.assertFalse(receipt["official_evidence"]["score_fields_parsed"])
        self.assertFalse(receipt["admission"]["official_score_imported"])
        self.assertTrue(bridge.validate_receipt(receipt))

    def test_vision_occlusion_requires_hidden_host_receipt(self):
        receipt = self._build(condition_id="vision_occlusion", hidden=True)
        self.assertEqual(receipt["condition_bridge"]["status"], "host_wrapper_required")
        self.assertTrue(receipt["condition_bridge"]["host_receipt_verified"])
        self.assertEqual(receipt["status"], "ready_for_independent_checker")

    def test_registered_but_unadmitted_condition_blocks_closed(self):
        receipt = self._build(condition_id="vision_camera_shake", hidden=True)
        self.assertEqual(receipt["status"], "blocked")
        self.assertFalse(receipt["admission"]["ready_for_independent_checker"])
        self.assertIn("not admitted", " ".join(receipt["blocking_reasons"]))
        self.assertFalse(receipt["admission"]["official_score_imported"])
        self.assertTrue(bridge.validate_receipt(receipt))

    def test_world_intervention_is_not_bridge_registered_without_world_hook(self):
        self.assertNotIn("world_environment_intervention", bridge.CONDITION_ADMISSION)
        self.assertIn("world_environment_intervention", bridge.REGISTERED_BUT_NOT_YET_ADMITTED)
        receipt = self._build(condition_id="world_environment_intervention", hidden=True)
        self.assertEqual(receipt["condition_bridge"]["status"], "not_admitted")
        self.assertEqual(receipt["status"], "blocked")

    def test_playground_can_never_be_score_eligible(self):
        receipt = self._build(phase="playground")
        self.assertEqual(receipt["status"], "blocked")
        self.assertIn("Playground", " ".join(receipt["blocking_reasons"]))
        self.assertFalse(receipt["admission"]["score_eligible"])

    def test_condition_hidden_mismatch_is_rejected(self):
        spec = bridge.EpisodeSpec(
            protocol="direct", phase="exam", scene="supermarket", target="A1",
            seed=0, condition_id="vision_occlusion", condition_hidden_from_policy=False,
            paired_clean_id="pair-0",
        )
        with self.assertRaises(bridge.BridgeError):
            spec.validate()

    def test_artifact_outside_run_root_is_rejected(self):
        outside = Path(self.tmp.name) / "outside.bin"
        outside.write_text("x", encoding="utf-8")
        spec = bridge.EpisodeSpec(
            protocol="direct", phase="exam", scene="supermarket", target="A1",
            seed=0, condition_id="clean", condition_hidden_from_policy=False,
            paired_clean_id="pair-0",
        )
        with self.assertRaises(bridge.BridgeError):
            bridge.build_episode_receipt(
                spec,
                run_root=self.root,
                condition_receipt=self._condition("clean", hidden=False),
                trajectory=outside,
                checker=self.host / "checker.json",
                manifest=self.host / "manifest.json",
                replay=self.host / "replay.json",
                preflight_receipt=self._preflight(),
                service_health_receipt=self._health(),
            )

    def test_sealed_libero_task_is_rejected(self):
        spec = bridge.EpisodeSpec(
            protocol="direct", phase="exam", scene="supermarket", target="A1",
            seed=0, condition_id="clean", condition_hidden_from_policy=False,
            paired_clean_id="pair-0", task_suite="libero_object", task_id=7,
        )
        with self.assertRaises(bridge.BridgeError):
            spec.validate()

    def test_codex087_host_conditions_are_admitted_but_still_score_free(self):
        matrix = bridge.build_support_matrix()
        rows = {row["condition_id"]: row for row in matrix["rows"]}
        for condition_id in (
            "vision_gaussian_noise", "vision_brightness", "vision_compression",
            "language_ambiguity", "language_distractor", "language_typo",
            "proprio_joint_state_noise", "execution_action_noise",
            "execution_action_dropout",
        ):
            self.assertEqual(rows[condition_id]["status"], "host_wrapper_required" if condition_id.startswith(("vision_", "language_", "proprio_")) else "host_proxy_required")
            self.assertFalse(rows[condition_id]["score_eligible"])
        self.assertEqual(matrix["physical_trials"], 0)
        self.assertFalse(matrix["official_score_imported"])

    def test_support_matrix_is_score_free_and_complete_for_admitted_rows(self):
        matrix = bridge.build_support_matrix()
        ids = {row["condition_id"] for row in matrix["rows"]}
        self.assertIn("clean", ids)
        self.assertIn("vision_occlusion", ids)
        self.assertIn("vision_camera_shake", ids)
        self.assertEqual(matrix["physical_trials"], 0)
        self.assertFalse(matrix["official_score_imported"])
        body = {key: value for key, value in matrix.items() if key != "matrix_sha256"}
        self.assertEqual(matrix["matrix_sha256"], bridge.digest(body))


if __name__ == "__main__":
    unittest.main()
