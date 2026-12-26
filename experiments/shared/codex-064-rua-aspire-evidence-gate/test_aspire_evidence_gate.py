from __future__ import annotations

import copy
from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import aspire_evidence_gate as gate


class AspireEvidenceGateTests(unittest.TestCase):
    def _fixture(self, *, phase: str = "exam", protocol: str = "direct"):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        policy = root / "policy"
        policy.mkdir()
        preflight = {
            "status": "passed",
            "policy_root": str(policy),
            "official_upstream": {"observed_commit": gate.EXPECTED_UPSTREAM},
            "entrypoint": gate.EXPECTED_ENTRYPOINT,
            "receipt_sha256": "a" * 64,
            "sealed_holdout_touched": False,
        }
        request = {
            "protocol": protocol,
            "phase": phase,
            "scene": "supermarket",
            "target": "A1" if protocol == "direct" else "B1",
            "seed": 26,
        }
        plan = {
            "protocol": protocol,
            "scene": request["scene"],
            "target": request["target"],
            "phase": phase,
            "upstream_commit": gate.EXPECTED_UPSTREAM,
            "policy_entrypoint": gate.EXPECTED_ENTRYPOINT,
            "playground_ref": "playground-A1-0",
            "depends_on": ["playground-A1-0"] if protocol == "transfer" else [],
        }
        usage = {
            "by_source": {
                "gateway": [
                    {"method": "api.model.open", "session_id": "gw-1"},
                    {"method": "api.model.coding", "session_id": "gw-1"},
                ],
                "policy": [
                    {"method": "api.model.request.attempt", "request_id": "req-1", "attempt": 0, "status": "completed"}
                ],
            }
        }
        ports = {"sam3": 8114, "contact_graspnet": 8115}
        health = {
            "sam3": {"status": "healthy", "port": 8114},
            "contact_graspnet": {"status": "healthy", "port": 8115},
        }
        run = {
            "declaration": "done",
            "events": [{"op": "read"}, {"op": "action"}, {"op": "done"}],
            "skill_provenance": {
                "downstream_reads": [{"path": "skills/search.py", "manifest_match": True}],
            },
        }
        manifest = "sha256  skills/search.py\n"
        return temp, policy, request, preflight, plan, usage, manifest, ports, health, run

    def _build(self, *, phase: str = "exam", protocol: str = "direct", request=None,
               preflight=None, plan=None, usage=None, manifest="__default__", ports=None,
               health=None, run=None):
        fixture = list(self._fixture(phase=phase, protocol=protocol))
        if request is not None: fixture[2] = request
        if preflight is not None: fixture[3] = preflight
        if plan is not None: fixture[4] = plan
        if usage is not None: fixture[5] = usage
        if manifest != "__default__": fixture[6] = manifest
        if ports is not None: fixture[7] = ports
        if health is not None: fixture[8] = health
        if run is not None: fixture[9] = run
        _, policy, request, preflight, plan, usage, manifest, ports, health, run = fixture
        manifest_digest = gate.bytes_digest(manifest.encode("utf-8")) if manifest is not None else None
        return gate.build_evidence_receipt(
            request=request, policy_root=policy, preflight_receipt=preflight,
            plan=plan, model_usage=usage, manifest_text=manifest,
            manifest_digest=manifest_digest, ports=ports, service_health=health, run=run,
        )

    def test_exam_requires_frozen_manifest_and_emits_ready_receipt(self):
        receipt = self._build()
        self.assertEqual(receipt["status"], "ready_for_independent_checker")
        self.assertTrue(receipt["phase"]["score_eligible"])
        self.assertTrue(receipt["checks"]["skill_provenance"]["matched_downstream_read_count"])
        self.assertEqual(receipt["score_boundary"]["physical_trials"], 0)
        self.assertFalse(receipt["admission"]["official_score_imported"])
        self.assertTrue(gate.validate_receipt(receipt))

    def test_zero_shot_exam_uses_baseline_without_skill_manifest(self):
        plan = copy.deepcopy(self._fixture(protocol="zero-shot")[4])
        plan.pop("playground_ref", None)
        plan.pop("depends_on", None)
        plan["input_version"] = "baseline"
        run = copy.deepcopy(self._fixture(protocol="zero-shot")[9])
        run["skill_provenance"] = {"downstream_reads": []}
        receipt = self._build(protocol="zero-shot", plan=plan, manifest=None, run=run)
        self.assertEqual(receipt["status"], "ready_for_independent_checker")
        self.assertTrue(receipt["phase"]["score_eligible"])
        self.assertEqual(receipt["phase"]["official_declaration"], "done")
        self.assertEqual(receipt["checks"]["skill_provenance"]["experience_source"], "baseline")
        self.assertFalse(receipt["checks"]["skill_provenance"]["skill_read_required"])
        self.assertTrue(gate.validate_receipt(receipt))

    def test_playground_without_manifest_is_ready_but_not_score_eligible(self):
        run = self._fixture(phase="playground")[9]
        run = copy.deepcopy(run)
        run["skill_provenance"] = {"downstream_reads": []}
        receipt = self._build(phase="playground", manifest=None, run=run)
        self.assertEqual(receipt["status"], "ready_for_independent_checker")
        self.assertFalse(receipt["phase"]["score_eligible"])
        self.assertIsNone(receipt["provenance"]["frozen_manifest_snapshot_sha256"])

    def test_exam_rejects_reset_and_skill_write(self):
        run = copy.deepcopy(self._fixture()[9])
        run["events"].append({"op": "reset"})
        result = self._evaluate(run=run)
        self.assertEqual(result["status"], "rejected")
        self.assertIn("forbidden", result["error"])
        self.assertTrue(gate.validate_receipt(result))

    def _evaluate(self, *, run=None, usage=None, ports=None, plan=None, phase="exam", protocol="direct"):
        fixture = list(self._fixture(phase=phase, protocol=protocol))
        result = gate.evaluate_evidence(
            request=fixture[2], policy_root=fixture[1], preflight_receipt=fixture[3],
            plan=plan if plan is not None else fixture[4],
            model_usage=usage if usage is not None else fixture[5],
            manifest_text=fixture[6], manifest_digest=gate.bytes_digest(fixture[6].encode()) if fixture[6] else None,
            ports=ports if ports is not None else fixture[7], service_health=fixture[8],
            run=run if run is not None else fixture[9],
        )
        return result

    def test_model_usage_rejects_duplicate_policy_attempt(self):
        usage = copy.deepcopy(self._fixture()[5])
        usage["by_source"]["policy"].append(copy.deepcopy(usage["by_source"]["policy"][0]))
        with self.assertRaises(gate.EvidenceGateError):
            self._build(usage=usage)

    def test_service_ports_must_be_distinct_and_healthy(self):
        ports = copy.deepcopy(self._fixture()[7])
        ports["contact_graspnet"] = ports["sam3"]
        result = self._evaluate(ports=ports)
        self.assertEqual(result["status"], "rejected")
        self.assertTrue("distinct" in result["error"] or "port mismatch" in result["error"])

    def test_transfer_requires_source_reference_and_done_is_not_score(self):
        plan = copy.deepcopy(self._fixture(protocol="transfer")[4])
        plan.pop("depends_on")
        plan.pop("playground_ref")
        result = self._evaluate(plan=plan, protocol="transfer")
        self.assertEqual(result["status"], "rejected")
        self.assertTrue("source/dependency" in result["error"] or "frozen Playground/source" in result["error"])
        valid = self._build(protocol="transfer")
        self.assertFalse(valid["phase"]["official_declaration_is_score"])


if __name__ == "__main__":
    unittest.main()
