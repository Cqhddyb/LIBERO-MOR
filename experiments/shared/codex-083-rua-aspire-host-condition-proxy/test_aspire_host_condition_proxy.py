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
class FakeRobotState:
    joint_positions: np.ndarray
    joint_velocities: np.ndarray
    gripper_positions: float = 1.0


@dataclass(frozen=True)
class FakeProprioObservation:
    cameras: dict[str, FakeCamera]
    robot_state: FakeRobotState
    marker: str = "same-frame"


@dataclass(frozen=True)
class FakeTaskContext:
    language: str
    task_id: int = 1


@dataclass(frozen=True)
class FakeArmCommand:
    target: np.ndarray
    gripper: float
    label: str = "primary"


@dataclass(frozen=True)
class FakeRobotAction:
    arms: dict[str, FakeArmCommand]
    unknown_numeric: float = 7.0
    metadata: str = "preserve"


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

    def test_observation_returned_by_step_and_trajectory_is_transformed(self):
        @dataclass(frozen=True)
        class Response:
            observation: object = None
            final_observation: object = None
        api = FakeApi()
        api.step = lambda cmd: Response(observation=api.get_observation())
        api.execute_trajectory = lambda path: Response(final_observation=api.get_observation())
        config = proxy.ConditionConfig("vision_occlusion", 0, "clean-0")
        wrapped, recorder = proxy.wrap_api(api, config, self.out)
        for result in [wrapped.step(1).observation, wrapped.execute_trajectory(2).final_observation]:
            self.assertTrue((result.cameras["agentview"].rgb == 0).any())
        for event in recorder.events[::2]:
            self.assertFalse(event["details"]["forwarded_previous_action"])
            self.assertEqual(event["before_sha256"], event["after_sha256"])
        wrapped, _ = proxy.wrap_api(api, proxy.ConditionConfig("execution_action_noise", 0, "clean-0"), self.out)
        with self.assertRaises(proxy.ProxyError):
            wrapped.execute_trajectory(2)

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

    def test_vision_brightness_and_compression_change_rgb_only(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="vision_brightness", seed=0, paired_clean_id="clean-0",
            brightness_gain=0.5,
        )
        wrapped, _ = proxy.wrap_api(api, config, self.out)
        observed = wrapped.get_observation()
        self.assertTrue(np.all(observed.cameras["agentview"].rgb == 128))
        self.assertTrue(np.all(observed.cameras["agentview"].depth_m == api.camera.depth_m))

        compressed = proxy.ConditionConfig(
            condition_id="vision_compression", seed=0, paired_clean_id="clean-0",
            compression_levels=4,
        )
        wrapped_compressed, _ = proxy.wrap_api(api, compressed, self.out / "compressed")
        compressed_obs = wrapped_compressed.get_observation()
        self.assertTrue(np.all(compressed_obs.cameras["agentview"].rgb == 255))

    def test_language_variants_require_and_apply_explicit_override(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="language_typo", seed=0, paired_clean_id="clean-0",
            language_override="put the red obect in the bowl",
        )
        wrapped, _ = proxy.wrap_api(api, config, self.out)
        context = wrapped.get_task_context()
        self.assertEqual(context.language, "put the red obect in the bowl")

    def test_proprio_noise_and_missing_are_host_visible_and_hashable(self):
        api = FakeApi()
        state = FakeRobotState(
            joint_positions=np.zeros(7), joint_velocities=np.ones(7),
        )
        raw = FakeProprioObservation(cameras={"agentview": api.camera}, robot_state=state)
        api.get_observation = lambda: raw  # type: ignore[method-assign]
        noisy = proxy.ConditionConfig(
            condition_id="proprio_joint_state_noise", seed=4, paired_clean_id="clean-0",
            joint_noise_std=0.1,
        )
        wrapped, _ = proxy.wrap_api(api, noisy, self.out / "noisy")
        noisy_obs = wrapped.get_observation()
        self.assertFalse(np.array_equal(noisy_obs.robot_state.joint_positions, state.joint_positions))
        self.assertTrue(np.array_equal(noisy_obs.cameras["agentview"].rgb, state_obs_rgb := raw.cameras["agentview"].rgb))

        missing = proxy.ConditionConfig(
            condition_id="proprio_missing", seed=4, paired_clean_id="clean-0",
            missing_channels=("joint_velocities",),
        )
        wrapped_missing, _ = proxy.wrap_api(api, missing, self.out / "missing")
        missing_obs = wrapped_missing.get_observation()
        self.assertTrue(np.all(missing_obs.robot_state.joint_velocities == 0.0))
        self.assertTrue(np.all(state.joint_velocities == 1.0))

    def test_execution_noise_and_dropout_are_deterministic_host_actions(self):
        api = FakeApi()
        noisy = proxy.ConditionConfig(
            condition_id="execution_action_noise", seed=7, paired_clean_id="clean-0",
            action_noise_std=0.1,
        )
        wrapped, _ = proxy.wrap_api(api, noisy, self.out / "action-noise")
        wrapped.action(np.zeros(3))
        self.assertEqual(len(api.calls), 1)
        self.assertFalse(np.array_equal(api.calls[0], np.zeros(3)))

        api2 = FakeApi()
        dropped = proxy.ConditionConfig(
            condition_id="execution_action_dropout", seed=7, paired_clean_id="clean-0",
            action_dropout_every=2,
        )
        wrapped2, _ = proxy.wrap_api(api2, dropped, self.out / "action-dropout")
        wrapped2.action(np.array([1.0, 1.0]))
        wrapped2.action(np.array([2.0, 2.0]))
        self.assertTrue(np.array_equal(api2.calls[0], api2.calls[1]))

    def test_robot_action_arms_target_is_noised_without_touching_gripper_or_metadata(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="execution_action_noise", seed=11, paired_clean_id="clean-0",
            action_noise_std=0.1,
        )
        wrapped, _ = proxy.wrap_api(api, config, self.out / "robot-action")
        action = FakeRobotAction(
            arms={
                "primary": FakeArmCommand(
                    target=np.zeros(3, dtype=np.float32), gripper=0.25,
                ),
            },
        )
        wrapped.action(action)
        forwarded = api.calls[0]
        self.assertIsInstance(forwarded, FakeRobotAction)
        self.assertFalse(np.array_equal(forwarded.arms["primary"].target, action.arms["primary"].target))
        self.assertEqual(forwarded.arms["primary"].gripper, action.arms["primary"].gripper)
        self.assertEqual(forwarded.arms["primary"].label, action.arms["primary"].label)
        self.assertEqual(forwarded.unknown_numeric, action.unknown_numeric)
        self.assertEqual(forwarded.metadata, action.metadata)

    def test_output_stale_action_has_distinct_receipt_hook(self):
        api = FakeApi()
        config = proxy.ConditionConfig(
            condition_id="output_stale_action", seed=0, paired_clean_id="clean-0",
            stale_action_steps=1,
        )
        wrapped, recorder = proxy.wrap_api(api, config, self.out / "stale")
        wrapped.action("first")
        wrapped.action("second")
        self.assertEqual(api.calls, ["first", "first"])
        receipt = recorder.build_receipt()
        self.assertEqual(receipt["canonical_condition"], "output_stale_action")
        self.assertEqual(receipt["injection_hook"], "action.queue.before_execute")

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
