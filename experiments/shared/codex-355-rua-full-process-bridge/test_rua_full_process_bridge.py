import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("bridge355", ROOT / "rua_full_process_bridge.py")
bridge = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = bridge
spec.loader.exec_module(bridge)

CARD_ROOT = ROOT.parent / "codex-041-full-process-diagnostic-card"
card_spec = importlib.util.spec_from_file_location("card041", CARD_ROOT / "full_process_card.py")
card = importlib.util.module_from_spec(card_spec)
assert card_spec.loader is not None
sys.modules[card_spec.name] = card
card_spec.loader.exec_module(card)

LIVE_ROOT = ROOT.parent / "codex-044-rua-roborsibench-live-host"
sys.path.insert(0, str(LIVE_ROOT))
live_spec = importlib.util.spec_from_file_location("live044", LIVE_ROOT / "roborsi_live_host.py")
live = importlib.util.module_from_spec(live_spec)
assert live_spec.loader is not None
sys.modules[live_spec.name] = live
live_spec.loader.exec_module(live)

ASPIRE_ROOT = ROOT.parent / "codex-033-rua-aspire"
sys.path.insert(0, str(ASPIRE_ROOT))
external_spec = importlib.util.spec_from_file_location("external033", ASPIRE_ROOT / "aspire_external.py")
external = importlib.util.module_from_spec(external_spec)
assert external_spec.loader is not None
sys.modules[external_spec.name] = external
external_spec.loader.exec_module(external)

SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64


class RUAFullProcessBridgeTest(unittest.TestCase):
    def receipt(self, *, unknown=False, sealed=False, boundary_ok=True):
        state = "unknown_execution" if unknown else "executed"
        trace = {
            "events": [{"op": "action", "execution_state": state}],
            "declaration": "give_up" if unknown else "done",
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_claimed": False,
        }
        boundary = {
            "physical_trials": 0 if boundary_ok else 1,
            "model_scores": 0,
            "official_score_claimed": False,
            "native_vla_leaderboard": False,
        }
        receipt = {
            "protocol": bridge.HOST_PROTOCOL,
            "manifest_sha256": SHA_A,
            "task": {
                "suite": "libero_goal", "task_id": 2, "seed_index": 0,
                "init_state_id": 4, "sealed_holdout_touched": sealed,
            },
            "trace": trace,
            "trace_sha256": bridge.digest(trace),
            "request_receipts": [{"request_id": "r0", "execution_state": state}],
            "score_boundary": boundary,
            "manifest": {"manifest_sha256": SHA_A},
        }
        receipt["receipt_sha256"] = bridge.digest(receipt)
        return receipt

    def checker(self, *, status="scored"):
        return {
            "episode_id": "rua-e0",
            "split": "robustness",
            "condition": "camera_cache_v1",
            "status": status,
            "checker_sha256": SHA_B,
            "trajectory_sha256": SHA_C if status == "scored" else None,
            "replay_sha256": SHA_D,
            "strict": True if status == "scored" else None,
            "strict20": True if status == "scored" else None,
            "relaxed": True if status == "scored" else None,
            "weak_success": True if status == "scored" else None,
            "weak_success_reasons": ["benign_collateral"] if status == "scored" else [],
            "events": {
                "route": 2, "first_grasp": 5, "transport": 12,
                "release": 20, "drop": None, "regrasp": None,
                "recovery": None, "terminal_hold": 21,
            },
            "timing_available": True,
            "timing": {
                "wall_s": 2.0, "sim_s": 1.0, "policy_wait_s": 0.4,
                "p50_latency_ms": 20.0, "p95_latency_ms": 40.0, "rtf": 0.5,
            },
            "ood": {"is_ood": True, "axes": ["sensor"], "seen_status": "held_out"},
        }

    def test_scored_checker_populates_card_and_worker_declaration_is_ignored(self):
        row = bridge.to_episode_row(self.receipt(), self.checker())
        self.assertEqual(row["status"], "scored")
        self.assertTrue(row["strict"])
        self.assertEqual(row["task_id"], "libero_goal::2")
        self.assertTrue(card.validate_episode(row))
        result = card.build_card([row], identity={
            "model": "external-rua", "backend": "rua",
            "run_id": "bridge-test", "native_vla_leaderboard": False,
            "official_aspire_score_claimed": False,
            "sealed_holdout_touched": False,
        })
        self.assertEqual(result["outcomes"]["strict"]["numerator"], 1)
        self.assertEqual(result["ood"]["by_axis"]["sensor"]["episodes"], 1)

    def test_unknown_execution_becomes_NC_not_zero(self):
        row = bridge.to_episode_row(self.receipt(unknown=True), self.checker())
        self.assertEqual(row["status"], "NC")
        self.assertIsNone(row["strict"])
        self.assertEqual(row["weak_success_reasons"], [])
        self.assertTrue(card.validate_episode(row))

    def test_non_scored_checker_is_preserved_without_outcomes(self):
        row = bridge.to_episode_row(self.receipt(), self.checker(status="not_run"))
        self.assertEqual(row["status"], "not_run")
        self.assertIsNone(row["strict"])
        self.assertTrue(card.validate_episode(row))

    def test_live_host_core_receipt_enters_same_card_contract(self):
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")
            task = {"suite": "libero_spatial", "task_id": 0,
                    "seed_index": 0, "init_state_id": 0,
                    "sealed_holdout_touched": False}
            keys = ("exam/instruction", "exam/frame", "view/front/rgb")

            def provider(frame, requested):
                values = {
                    "exam/instruction": "pick the red block and place it in the bowl",
                    "exam/frame": frame,
                    "view/front/rgb": {"format": "png", "frame": frame},
                }
                return {key: values[key] for key in requested}

            def executor(payload, admitted):
                return {"executed_steps": admitted, "simulation_steps": admitted}

            def worker(host):
                host.read(keys)
                host.action({"action_type": "joint_delta", "values": [0.0]}, steps=2)
                # The bridge must use the independent checker, not this declaration.
                host.give_up(reason="worker declaration is not a score", declaration_source="agent")

            receipt = live.build_live_host_receipt(
                policy_root=policy, task=task, phase="exam", seed=17,
                available_keys=keys, step_budget=4,
                observation_provider=provider, action_executor=executor,
                worker=worker, independent_check_passed=False, wall_ms=2000.0,
            )
            checker = self.checker()
            checker["episode_id"] = "live-host-e0"
            checker["condition"] = "live_host_core"
            row = bridge.to_episode_row(receipt, checker)
            self.assertEqual(row["status"], "scored")
            self.assertTrue(card.validate_episode(row))

    def test_boundary_and_sealed_task_fail_closed(self):
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(self.receipt(boundary_ok=False), self.checker())
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(self.receipt(sealed=True), self.checker())

    def test_checker_evidence_is_required_for_scored_row(self):
        bad = self.checker()
        bad["trajectory_sha256"] = None
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(self.receipt(), bad)

    def test_receipt_digest_is_verified_before_checker_is_read(self):
        bad = self.receipt()
        bad["trace"]["declaration"] = "tampered"
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(bad, self.checker())


if __name__ == "__main__":
    unittest.main(verbosity=2)
