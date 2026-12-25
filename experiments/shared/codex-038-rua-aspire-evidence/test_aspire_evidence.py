from pathlib import Path
import json
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aspire_evidence as evidence

EXTERNAL = HERE.parent / "codex-033-rua-aspire"
INTEROP = HERE.parent / "codex-036-rua-aspire-interop"
sys.path.insert(0, str(EXTERNAL))
sys.path.insert(0, str(INTEROP))
import aspire_external as external
import aspire_run as interop


def _usage():
    row = {
        "call_id": "gateway:1",
        "method": "api.model.coding",
        "source": "gateway",
        "prompt_sha256": "a" * 64,
        "response_sha256": "b" * 64,
        "tokens": 3,
        "latency_ms": 1.5,
    }
    policy = dict(row)
    policy.update({
        "call_id": "policy:1",
        "method": "api.model.request",
        "source": "policy",
        "prompt_sha256": "c" * 64,
        "response_sha256": "d" * 64,
    })
    return {"by_source": {"gateway": [row], "policy": [policy]}}


def _fixture(root):
    root = Path(root)
    policy = external.synthetic_policy_root(root / "policy")
    manifest = external.build_manifest(
        policy,
        adapter_revision="a11a11a",
        requested_keys=["exam/instruction", "exam/frame"],
        available_keys=["exam/instruction", "exam/frame"],
    )
    plan = interop.build_run_plan(
        policy,
        scene="supermarket",
        target="A1",
        output_root=root / "runs",
        runtime_launcher=root / "launch.py",
    )
    trace = {
        "protocol": external.PROTOCOL,
        "manifest_sha256": manifest["manifest_sha256"],
        "phase": "exam",
        "seed": 23,
        "available_keys": ["exam/instruction", "exam/frame"],
        "events": [
            {"op": "read", "frame": 0,
             "requested_keys": ["exam/instruction"],
             "delivered_keys": ["exam/instruction"], "denied_keys": [],
             "observation_ref": "obs:0"},
            {"op": "action", "frame": 0, "requested_steps": 4,
             "admitted_steps": 4, "executed_steps": 4, "charged_steps": 4,
             "budget_before": 20, "budget_after": 16, "status": "executed",
             "observation_ref": "obs:1"},
            {"op": "done", "declaration_source": "agent"},
        ],
        "declaration": "done",
        "independent_check": {"passed": True},
        "autonomous_success": True,
        "model_usage": _usage(),
        "timing": {"wall_ms": 125.0, "simulation_steps": 4,
                   "inference_wait_ms": 32.0},
        "physical_trials": 0,
        "model_scores": 0,
        "official_score_claimed": False,
    }
    health = {
        "passed": True,
        "services": {
            name: {"port": manifest["surface_manifest"]["services"][name],
                   "healthy": True, "evidence_sha256": "a" * 64}
            for name in external.REQUIRED_SERVICES
        },
    }
    ipc = {"protocol": "atlas-rua-external-worker-ipc-v1", "passed": True,
           "receipt_sha256": "b" * 64}
    task = {"suite": "libero_spatial", "task_id": 0, "seed": 23,
            "sealed_holdout_touched": False}
    physical = {
        "strict": True, "strict20_defined": True, "strict20": True,
        "relaxed": True, "other_run3": False,
        "intervention_delivered": True, "recovered": True,
        "strict_after_recovery": True, "replay_sha256": "c" * 64,
    }
    artifact_root = root / "artifacts"
    (artifact_root / "behavior").mkdir(parents=True)
    (artifact_root / "plan.json").write_text(
        json.dumps({"protocol": "direct", "source": "playground/A1-0",
                    "dependencies": []}, sort_keys=True) + "\n",
        encoding="utf-8")
    (artifact_root / "model-usage.json").write_text(
        json.dumps(_usage(), sort_keys=True) + "\n", encoding="utf-8")
    frozen = b"".join([
        b"a" * 64 + b"  behavior/grasp.py\n",
        b"b" * 64 + b"  behavior/place.py\n",
    ])
    (artifact_root / "behavior/frozen-manifest.sha256").write_bytes(frozen)
    lifecycle = {
        "playground": {
            "coordinator_calls": 1, "reset_calls": 1,
            "revision_replays": 1, "skill_writes": 1, "submitted": True,
            "frozen_manifest_sha256": evidence.digest(frozen),
            "skill_reads": [{"name": "behavior/grasp.py", "sha256": "a" * 64,
                             "phase": "playground", "frame": 2}],
        },
        "exam": {
            "started_from_frozen_manifest_sha256": evidence.digest(frozen),
            "coordinator_calls": 0, "reset_calls": 0, "revision_replays": 0,
            "skill_writes": 0,
            "skill_reads": [{"name": "behavior/grasp.py", "sha256": "a" * 64,
                             "phase": "exam", "frame": 0}],
        },
    }
    return locals()


class AspireEvidenceTest(unittest.TestCase):
    def test_contract_is_explicit_and_score_free(self):
        contract = evidence.contract()
        self.assertEqual(contract["upstream_revision"], external.ASPIRE_UPSTREAM_REVISION)
        self.assertIn("behavior/frozen-manifest.sha256", contract["required_artifacts"])
        self.assertFalse(contract["score_boundary"]["native_vla_leaderboard"])

    def test_live_policy_tree_and_lifecycle_are_verified(self):
        with tempfile.TemporaryDirectory() as name:
            f = _fixture(name)
            self.assertTrue(evidence.verify_policy_tree(f["policy"], f["manifest"]))
            summary = evidence.validate_lifecycle(
                f["lifecycle"],
                frozen_manifest_raw=(f["artifact_root"] / "behavior/frozen-manifest.sha256").read_bytes(),
            )
            self.assertEqual(summary["frozen_skill_count"], 2)

    def test_bundle_reconciles_plan_usage_and_frozen_manifest(self):
        with tempfile.TemporaryDirectory() as name:
            f = _fixture(name)
            bundle = evidence.build_evidence_bundle(
                policy_root=f["policy"], artifact_root=f["artifact_root"],
                manifest=f["manifest"], run_plan=f["plan"], trace=f["trace"],
                lifecycle=f["lifecycle"], task=f["task"], ipc=f["ipc"],
                service_health=f["health"], physical=f["physical"],
            )
            self.assertTrue(evidence.validate_evidence_bundle_from_root(
                bundle, f["artifact_root"]))
            self.assertFalse(bundle["score_boundary"]["native_vla_leaderboard"])

    def test_exam_cannot_mutate_or_rewrite_frozen_skills(self):
        with tempfile.TemporaryDirectory() as name:
            f = _fixture(name)
            bad = json.loads(json.dumps(f["lifecycle"]))
            bad["exam"]["skill_writes"] = 1
            with self.assertRaises(ValueError):
                evidence.validate_lifecycle(
                    bad,
                    frozen_manifest_raw=(f["artifact_root"] / "behavior/frozen-manifest.sha256").read_bytes(),
                )
            bad = json.loads(json.dumps(f["lifecycle"]))
            bad["exam"]["skill_reads"][0]["sha256"] = "f" * 64
            with self.assertRaises(ValueError):
                evidence.validate_lifecycle(
                    bad,
                    frozen_manifest_raw=(f["artifact_root"] / "behavior/frozen-manifest.sha256").read_bytes(),
                )

    def test_transfer_plan_requires_dependencies(self):
        with self.assertRaises(ValueError):
            evidence.validate_plan_artifact({
                "protocol": "transfer", "source": "playground/B1-0",
                "dependencies": [],
            })


if __name__ == "__main__":
    unittest.main()
