from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
BRIDGE_DIR = HERE.parent / "codex-082-rua-roborsibench-aspire-operational-bridge"
for path in (HERE, BRIDGE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import aspire_host_condition_proxy as proxy  # noqa: E402
import aspire_episode_bridge as bridge  # noqa: E402


@dataclass(frozen=True)
class FakeCamera:
    rgb: np.ndarray
    depth_m: np.ndarray
    label: str = "camera"


@dataclass(frozen=True)
class FakeObservation:
    cameras: dict[str, FakeCamera]
    marker: str = "same-frame"


@dataclass(frozen=True)
class FakeTaskContext:
    language: str
    task_id: int = 1


class FakeRobot:
    def __init__(self, owner: "FakeApi") -> None:
        self.owner = owner

    def get_state(self) -> str:
        return "state"

    def move_joints(self, value: str) -> dict[str, object]:
        self.owner.calls.append(("move_joints", value))
        return {"ok": True, "value": value}


class FakeApi:
    def __init__(self) -> None:
        self.calls: list[object] = []
        self.robot = FakeRobot(self)
        self.camera = FakeCamera(
            rgb=np.full((8, 10, 3), 255, dtype=np.uint8),
            depth_m=np.full((8, 10), 0.5, dtype=np.float32),
        )

    def get_observation(self) -> FakeObservation:
        return FakeObservation(cameras={"agentview": self.camera})

    def get_task_context(self) -> FakeTaskContext:
        return FakeTaskContext(language="put the red object in the bowl")

    def action(self, value: str) -> dict[str, object]:
        self.calls.append(value)
        return {"ok": True, "value": value}

    def step(self, value: str) -> dict[str, object]:
        return self.action(value)


class HostConditionProxyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_vision_occlusion_changes_rgb_only_and_records_event(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="vision_occlusion",
            seed=0,
            paired_clean_id="clean-0",
        )
        wrapped, recorder = proxy.wrap_api(api, config, self.out)
        observed = wrapped.get_observation()
        original = api.get_observation()
        self.assertTrue(np.any(observed.cameras["agentview"].rgb == 0))
        self.assertTrue(np.all(observed.cameras["agentview"].depth_m == original.cameras["agentview"].depth_m))
        self.assertTrue(np.all(original.cameras["agentview"].rgb == 255))
        self.assertEqual(len(recorder.events), 1)
        self.assertEqual(recorder.events[0]["event"], "observation")

    def test_language_paraphrase_replaces_only_task_language(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="language_paraphrase",
            seed=0,
            paired_clean_id="clean-0",
            language_override="place the crimson item inside the bowl",
        )
        wrapped, _ = proxy.wrap_api(api, config, self.out)
        context = wrapped.get_task_context()
        self.assertEqual(context.language, "place the crimson item inside the bowl")
        self.assertEqual(context.task_id, 1)
        self.assertEqual(api.get_task_context().language, "put the red object in the bowl")

    def test_nested_robot_move_joints_uses_same_action_gate(self):
        api = FakeApi()
        slept: list[float] = []
        config = proxy.ConditionConfig(
            condition_id="action_delay",
            seed=0,
            paired_clean_id="clean-0",
            action_delay_s=0.1,
        )
        recorder = proxy.ConditionRecorder(config)
        wrapped = proxy.AspireConditionProxy(api, config, recorder, sleep=slept.append)
        result = wrapped.robot.move_joints("target")
        self.assertEqual(result["value"], "target")
        self.assertEqual(slept, [0.1])
        self.assertEqual(api.calls, [("move_joints", "target")])
        self.assertEqual(recorder.events[0]["event"], "robot.move_joints")

    def test_action_delay_and_stale_action_are_host_side(self):
        api = FakeApi()
        slept: list[float] = []
        config = proxy.ConditionConfig(
            condition_id="action_delay",
            seed=0,
            paired_clean_id="clean-0",
            action_delay_s=0.25,
            stale_action_steps=1,
        )
        recorder = proxy.ConditionRecorder(config, clock=lambda: 10.0)
        wrapped = proxy.AspireConditionProxy(api, config, recorder, sleep=slept.append)
        wrapped.action("first")
        wrapped.action("second")
        self.assertEqual(slept, [0.25, 0.25])
        self.assertEqual(api.calls, ["first", "first"])
        self.assertEqual([row["event"] for row in recorder.events], ["action", "action"])

    def test_clean_is_passthrough_and_receipt_is_hash_bound(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="clean",
            seed=0,
            paired_clean_id="clean-0",
            hidden_from_policy=False,
        )
        wrapped, recorder = proxy.wrap_api(api, config, self.out)
        self.assertEqual(wrapped.get_observation(), api.get_observation())
        receipt_path, events_path = recorder.write()
        self.assertTrue(receipt_path.is_file())
        self.assertTrue(events_path.is_file())
        receipt = proxy.json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertTrue(proxy.validate_receipt(receipt))
        self.assertFalse(receipt["official_score_imported"])

    def test_proxy_receipt_plugs_into_operational_bridge(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="vision_occlusion",
            seed=0,
            paired_clean_id="aspire-transfer-supermarket-B1-seed0-clean",
        )
        wrapped, recorder = proxy.wrap_api(api, config, self.out / "vla_diag")
        wrapped.get_observation()
        condition_path, _ = recorder.write()
        run_root = self.out / "run"
        run_root.mkdir()
        for name, contents in {
            "plan.json": "{}",
            "report.json": "{}",
            "model-usage.json": "{}",
            "frozen-manifest.sha256": "fixture",
            "run.json": "{}",
            "receipt.json": "{}",
            "events.json": "[]",
            "trace.json": "[]",
        }.items():
            (run_root / name).write_text(contents, encoding="utf-8")
        host = run_root / "vla_diag"
        host.mkdir()
        (host / "host-condition-receipt.json").write_bytes(condition_path.read_bytes())
        (host / "condition-events.json").write_bytes((condition_path.parent / "condition-events.json").read_bytes())
        for name in ("trajectory.bin", "checker.json", "manifest.json", "replay.json"):
            (host / name).write_text("fixture", encoding="utf-8")
        spec = bridge.EpisodeSpec(
            protocol="transfer", phase="exam", scene="supermarket", target="B1",
            seed=0, condition_id="vision_occlusion", condition_hidden_from_policy=True,
            paired_clean_id="aspire-transfer-supermarket-B1-seed0-clean",
        )
        preflight = {
            "status": "passed",
            "policy_root": str(self.out / "policy"),
            "sealed_holdout_touched": False,
            "official_upstream": {"observed_commit": bridge.EXPECTED_UPSTREAM},
            "score_boundary": dict(bridge.preflight.SCORE_BOUNDARY),
            "receipt_sha256": "fixture",
        }
        health = {"status": "healthy", "health_check_performed": True, "receipt_sha256": "fixture"}
        docs = {
            "protocol": bridge.docs_conformance.PROTOCOL,
            "experiment": bridge.docs_conformance.EXPERIMENT,
            "adapter_revision": bridge.docs_conformance.ADAPTER_REVISION,
            "documentation": bridge.docs_conformance.DOC_URL,
            "policy_root": str(self.out / "policy"),
            "official_upstream": {"observed_commit": bridge.EXPECTED_UPSTREAM},
            "preflight": {}, "layout": {}, "ports": {},
            "service_boundary": {}, "lifecycle": {}, "bundle_manifest": {},
            "score_boundary": dict(bridge.docs_conformance.SCORE_BOUNDARY),
            "sealed_holdout_touched": False, "status": "passed",
            "errors": [], "warnings": [],
        }
        docs["receipt_sha256"] = bridge.docs_conformance.digest(docs)
        receipt = bridge.build_episode_receipt(
            spec,
            run_root=run_root,
            condition_receipt=host / "host-condition-receipt.json",
            trajectory=host / "trajectory.bin",
            checker=host / "checker.json",
            manifest=host / "manifest.json",
            replay=host / "replay.json",
            preflight_receipt=preflight,
            service_health_receipt=health,
            docs_conformance_receipt=docs,
        )
        self.assertEqual(receipt["status"], "ready_for_independent_checker")
        self.assertTrue(receipt["condition_bridge"]["host_receipt_verified"])

    def test_unsupported_proprioception_does_not_fabricate_state(self):
        config = proxy.ConditionConfig(
            condition_id="proprio_dropout",
            seed=0,
            paired_clean_id="clean-0",
        )
        with self.assertRaises(proxy.ProxyError):
            config.validate()

    def test_invalid_action_delay_is_rejected(self):
        config = proxy.ConditionConfig(
            condition_id="action_delay",
            seed=0,
            paired_clean_id="clean-0",
        )
        with self.assertRaises(proxy.ProxyError):
            config.validate()


if __name__ == "__main__":
    unittest.main()
