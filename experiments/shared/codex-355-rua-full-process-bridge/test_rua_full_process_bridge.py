import importlib.util
from pathlib import Path
import sys
import unittest
import tempfile
import json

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
    @staticmethod
    def reseal(receipt):
        receipt["trace_sha256"] = live.digest(receipt["trace"])
        receipt["receipt_sha256"] = live.digest({k:v for k,v in receipt.items() if k != "receipt_sha256"})
        return receipt

    def receipt(self, *, unknown=False, sealed=False, boundary_ok=True, phase="exam", late=False, executed=1):
        def worker(host):
            host.read(["exam/frame"])
            action = host.action({"action_type": "joint_delta", "values": [0.]})
            host.request_status("not-in-log" if unknown else action["request_id"])
            if late:
                host.action({"action_type": "joint_delta", "values": [0.]})
            host.done(reason="完成声明不是裁判结论")
        with tempfile.TemporaryDirectory() as name:
            receipt = live.build_live_host_receipt(
                policy_root=external.synthetic_policy_root(Path(name)/"policy"),
                task=dict(suite="libero_goal", task_id=2, seed_index=0,
                          init_state_id=4, sealed_holdout_touched=False),
                phase=phase, seed=17, available_keys=("exam/frame",), step_budget=4,
                observation_provider=lambda frame, keys: {"exam/frame":frame},
                action_executor=lambda payload, steps: executed,
                worker=worker, independent_check_passed=False, wall_ms=2000.)
        receipt["score_boundary"]["physical_trials"] = 0 if boundary_ok else 1
        receipt["task"]["sealed_holdout_touched"] = sealed
        return self.reseal(receipt)

    def checker(self, receipt=None, *, status="scored"):
        if receipt is None:
            receipt = self.receipt()
        return {
            "host_receipt_sha256": receipt["receipt_sha256"],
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
                "wall_s": 2.0, "sim_s": 1.0, "policy_wait_s": 0.0,
                "p50_latency_ms": 20.0, "p95_latency_ms": 40.0, "rtf": 0.5,
            },
            "ood": {"is_ood": True, "axes": ["sensor"], "seen_status": "held_out"},
        }

    def test_scored_checker_populates_card_and_worker_declaration_is_ignored(self):
        row = bridge.to_episode_row(self.receipt(), self.checker())
        self.assertEqual(row["status"], "scored")
        self.assertTrue(row["strict"])
        self.assertEqual(row["task_id"], "2")
        self.assertTrue(card.validate_episode(row))
        result = card.build_card([row], identity={
            "model": "external-rua", "backend": "rua",
            "run_id": "bridge-test", "native_vla_leaderboard": False,
            "official_aspire_score_claimed": False,
            "sealed_holdout_touched": False,
        }, manifest_task_keys=["libero_goal::2"])
        self.assertEqual(result["coverage"]["manifest_task_coverage"]["rate"], 1)
        self.assertEqual(result["outcomes"]["strict"]["numerator"], 1)
        self.assertEqual(result["ood"]["by_axis"]["sensor"]["episodes"], 1)

    def test_unknown_execution_becomes_NC_not_zero(self):
        host = self.receipt(unknown=True)
        row = bridge.to_episode_row(host, self.checker(host))
        self.assertEqual(row["status"], "NC")
        self.assertIsNone(row["strict"])
        self.assertEqual(row["weak_success_reasons"], [])
        self.assertTrue(all(v is None for v in row["events"].values()))
        for k in ("trajectory_sha256", "checker_sha256", "replay_sha256"):
            self.assertIsNone(row["provenance"][k])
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
            checker = self.checker(receipt)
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

    def test_cross_receipt_does_not_score(self):
        receipt = self.receipt()
        checker = self.checker(receipt)
        receipt["task"]["init_state_id"] += 1
        with self.assertRaisesRegex(bridge.BridgeError, "not bound"):
            bridge.to_episode_row(self.reseal(receipt), checker)

    def test_real_wire_projection_cannot_be_scored(self):
        projection = ROOT.parent/"codex-359-rua-aspire-wire"/"receipt.json"
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(json.loads(projection.read_bytes()), self.checker())

    def test_multiple_actions_must_be_ordered_unique_and_charged(self):
        host = self.receipt(late=True)
        self.assertTrue(bridge.to_episode_row(host, self.checker(host))["strict"])
        for mutate in (lambda r: r["request_receipts"].reverse(),
                       lambda r: r["request_receipts"][1].update(request_id="action-0001"),
                       lambda r: r["trace"]["events"][3].update(budget_before=2, budget_after=1),
                       lambda r: r["trace"]["events"][2].update(request_id="action-0002"),
                       lambda r: r["trace"]["events"][2].update(frame=0),
                       lambda r: r["trace"]["events"].insert(0, {"op": "give_up"})):
            host = self.receipt(late=True)
            mutate(host)
            self.reseal(host)
            with self.assertRaises(bridge.BridgeError):
                bridge.to_episode_row(host, self.checker(host))

    def test_no_execution_and_invalid_evidence_do_not_score(self):
        host = self.receipt(executed=0)
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(host, self.checker(host))
        checker = self.checker(host, status="invalid")
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(host, checker)
        checker.update(trajectory_sha256=SHA_C, replay_sha256=None)
        row = bridge.to_episode_row(host, checker)
        self.assertEqual(row["status"], "invalid")
        self.assertIsNone(row["strict"])

    def test_only_followed_can_be_nullable_on_a_scored_row(self):
        host = self.receipt()
        checker = self.checker(host)
        del checker["strict20"]
        self.assertIsNone(bridge.to_episode_row(host, checker)["strict20"])
        del checker["strict"]
        with self.assertRaises(bridge.BridgeError):
            bridge.to_episode_row(host, checker)

    def test_missing_replay_timing_and_eligibility(self):
        receipt = self.receipt()
        for change in (lambda c: c.update(replay_sha256=None),
                       lambda c: c["timing"].update(rtf=2),
                       lambda c: c["timing"].update(policy_wait_s=3),
                       lambda c: c["timing"].update(policy_wait_s=0.1),
                       lambda c: c["timing"].update(wall_s=4, rtf=0.25),
                       lambda c: c["timing"].update(p95_latency_ms=0),
                       lambda c: c["ood"].update(seen_status="invented")):
            checker = self.checker(receipt)
            change(checker)
            with self.assertRaises(bridge.BridgeError):
                bridge.to_episode_row(receipt, checker)

    def test_unknown_then_dispatch_and_playground_refused(self):
        for host in (self.receipt(unknown=True, late=True), self.receipt(phase="playground")):
            with self.assertRaises(bridge.BridgeError):
                bridge.to_episode_row(host, self.checker(host))

    def test_rehashed_receipt_still_needs_consistent_bindings(self):
        for mutate in (lambda d: d["request_receipts"].clear(),
                       lambda d: d["request_receipts"][0].update(executed_steps=2),
                       lambda d: d["request_receipts"][0].update(start_frame=2),
                       lambda d: d["manifest"].update(manifest_sha256=SHA_A),
                       lambda d: d["trace"].update(available_keys=["exam/instruction"])):
            host = self.receipt()
            mutate(host)
            self.reseal(host)
            with self.assertRaises(bridge.BridgeError):
                bridge.to_episode_row(host, self.checker(host))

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
