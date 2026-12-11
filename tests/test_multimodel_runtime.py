from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path
from unittest.mock import patch

import numpy as np

from libero.libero.benchmark.models.cogact_adapter import _cogact_action_to_libero
from libero.libero.benchmark.models.groot_adapter import (
    _GR00TBackend,
    _groot_action_chunk,
    _resolve_suite_checkpoint,
)
from libero.libero.benchmark.vla_adapters import VLAObservation
from libero.libero.benchmark.vla_adapters import _lerobot_pi0_checkpoint


ROOT = Path(__file__).resolve().parents[1]


def _load_headless_module():
    path = ROOT / "scripts" / "run_headless.py"
    spec = importlib.util.spec_from_file_location("test_run_headless", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cogact_action_uses_libero_gripper_convention() -> None:
    close = _cogact_action_to_libero(np.array([0, 0, 0, 0, 0, 0, 0], dtype=np.float32))
    open_ = _cogact_action_to_libero(np.array([0, 0, 0, 0, 0, 0, 1], dtype=np.float32))

    assert close.dtype == np.float32
    assert close[-1] == 1.0
    assert open_[-1] == -1.0


def test_headless_jax_preload_preserves_script_arguments() -> None:
    module = _load_headless_module()
    command = module._with_jax_preload(
        ["/env/bin/python", "scripts/evaluate_vla.py", "--policy", "octo"],
        "/fallback/python",
    )

    assert command[0] == "/env/bin/python"
    assert command[1] == "-c"
    assert "jax.devices()" in command[2]
    assert command[3:] == ["scripts/evaluate_vla.py", "--policy", "octo"]


def test_pi0_libero_stats_match_published_checkpoint_statistics() -> None:
    stats_path = ROOT / "configs" / "assets" / "pi0_libero" / "norm_stats.json"
    stats = json.loads(stats_path.read_text(encoding="utf-8"))["norm_stats"]

    assert len(stats["state"]["mean"]) == 8
    assert len(stats["actions"]["mean"]) == 7
    assert stats["state"]["mean"][0] == -0.04651923477649689
    assert stats["actions"]["q01"][-1] == -1.0
    assert stats["actions"]["q99"][-1] == 0.9995999336242676


def test_pi0_adapter_bundled_stats_path_resolves_inside_repository() -> None:
    adapter_path = ROOT / "libero" / "libero" / "benchmark" / "vla_adapters.py"
    expected = adapter_path.resolve().parents[3] / "configs" / "assets" / "pi0_libero" / "norm_stats.json"

    assert expected == ROOT / "configs" / "assets" / "pi0_libero" / "norm_stats.json"
    assert expected.is_file()


def test_lerobot_pi0_checkpoint_detection(tmp_path: Path) -> None:
    checkpoint = tmp_path / "pi0"
    checkpoint.mkdir()
    (checkpoint / "model.safetensors").touch()
    (checkpoint / "config.json").write_text(
        json.dumps({"type": "pi0", "input_features": {"observation.state": {"shape": [8]}}}),
        encoding="utf-8",
    )

    assert _lerobot_pi0_checkpoint(checkpoint)
    (checkpoint / "config.json").write_text(
        json.dumps({"type": "pi05", "input_features": {"observation.state": {"shape": [8]}}}),
        encoding="utf-8",
    )
    assert not _lerobot_pi0_checkpoint(checkpoint)


def test_univla_source_uses_official_decoder_bound_order_and_history() -> None:
    source = (ROOT / "libero" / "libero" / "benchmark" / "models" / "univla_adapter.py").read_text(
        encoding="utf-8"
    )

    low = source.index('np.asarray(stats["q01"])')
    high = source.index('np.asarray(stats["q99"])')
    assert low < high
    assert "History action {self._history[-1]}" in source
    assert "self._get_libero_image(raw, 224)" in source


def test_groot_suite_checkpoint_resolution(tmp_path: Path) -> None:
    suite = tmp_path / "libero_object"
    suite.mkdir()
    (suite / "config.json").write_text("{}", encoding="utf-8")

    assert _resolve_suite_checkpoint(str(tmp_path), "libero_object") == suite
    assert _resolve_suite_checkpoint(str(suite), None) == suite


def test_groot_action_conversion_matches_official_libero_gripper() -> None:
    action = {
        key: np.zeros((1, 2, 1), dtype=np.float32)
        for key in ("x", "y", "z", "roll", "pitch", "yaw", "gripper")
    }
    action["gripper"][0, :, 0] = [0.25, 0.75]

    chunk = _groot_action_chunk(action)

    assert chunk.shape == (2, 7)
    np.testing.assert_array_equal(chunk[:, -1], np.array([1.0, -1.0], dtype=np.float32))


def test_groot_backend_uses_official_libero_protocol_and_eight_step_queue(
    tmp_path: Path, monkeypatch
) -> None:
    checkpoint = tmp_path / "checkpoints" / "libero_object"
    checkpoint.mkdir(parents=True)
    (checkpoint / "config.json").write_text("{}", encoding="utf-8")
    repo = tmp_path / "Isaac-GR00T"
    repo.mkdir()

    class FakeGr00tPolicy:
        instances = []

        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.observations = []
            self.reset_count = 0
            self.instances.append(self)

        def reset(self):
            self.reset_count += 1
            return {}

        def get_action(self, observation):
            self.observations.append(observation)
            result = {}
            for column, key in enumerate(("x", "y", "z", "roll", "pitch", "yaw")):
                values = np.arange(16, dtype=np.float32) / 100.0 + column / 10.0
                result[key] = values[None, :, None]
            result["gripper"] = np.full((1, 16, 1), 0.75, dtype=np.float32)
            return result, {"fake": True}

    gr00t_module = types.ModuleType("gr00t")
    policy_package = types.ModuleType("gr00t.policy")
    policy_module = types.ModuleType("gr00t.policy.gr00t_policy")
    policy_module.Gr00tPolicy = FakeGr00tPolicy
    monkeypatch.setitem(sys.modules, "gr00t", gr00t_module)
    monkeypatch.setitem(sys.modules, "gr00t.policy", policy_package)
    monkeypatch.setitem(sys.modules, "gr00t.policy.gr00t_policy", policy_module)

    backend = _GR00TBackend(
        str(checkpoint.parent),
        repo_path=str(repo),
        suite="libero_object",
        device="cuda:0",
        num_open_loop_steps=8,
    )
    image = np.arange(4 * 5 * 3, dtype=np.uint8).reshape(4, 5, 3)
    wrist = np.flip(image, axis=1).copy()
    raw = {
        "agentview_image": image,
        "robot0_eye_in_hand_image": wrist,
        "robot0_eef_pos": np.array([0.1, 0.2, 0.3], dtype=np.float32),
        "robot0_eef_quat": np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float32),
        "robot0_gripper_qpos": np.array([0.4, 0.5], dtype=np.float32),
    }
    observation = VLAObservation(
        images={"agentview_image": image, "robot0_eye_in_hand_image": wrist},
        proprioception={},
        language="pick up the object",
        raw=raw,
    )

    actions = [backend.predict(observation) for _ in range(8)]
    ninth = backend.predict(observation)
    fake = FakeGr00tPolicy.instances[0]
    model_obs = fake.observations[0]

    assert fake.kwargs == {
        "embodiment_tag": "LIBERO_PANDA",
        "model_path": str(checkpoint),
        "device": "cuda:0",
        "strict": True,
    }
    assert len(fake.observations) == 2
    assert model_obs["video"]["image"].shape == (1, 1, 4, 5, 3)
    np.testing.assert_array_equal(model_obs["video"]["image"][0, 0], image[::-1, ::-1])
    np.testing.assert_array_equal(
        model_obs["video"]["wrist_image"][0, 0], wrist[::-1, ::-1]
    )
    np.testing.assert_allclose(model_obs["state"]["gripper"], [[[0.4, 0.5]]])
    assert model_obs["language"]["annotation.human.action.task_description"] == [
        ["pick up the object"]
    ]
    assert all(action.shape == (7,) for action in actions)
    assert actions[0][-1] == -1.0
    np.testing.assert_allclose(actions[7][0], 0.07)
    np.testing.assert_allclose(ninth[0], 0.0)

    backend.reset()
    assert fake.reset_count == 1


def test_groot_backend_server_mode_does_not_import_model_runtime(tmp_path: Path) -> None:
    checkpoint = tmp_path / "libero_object"
    checkpoint.mkdir()
    (checkpoint / "config.json").write_text("{}", encoding="utf-8")

    class FakeClient:
        def __init__(self, host, port, timeout_ms):
            self.arguments = (host, port, timeout_ms)
            self.pings = 0
            self.resets = 0
            self.closed = False

        def ping(self):
            self.pings += 1

        def reset(self):
            self.resets += 1

        def close(self):
            self.closed = True

    with patch(
        "libero.libero.benchmark.models.groot_adapter._GR00TClient", FakeClient
    ):
        backend = _GR00TBackend(
            str(checkpoint),
            repo_path=str(tmp_path / "source-does-not-need-to-exist"),
            server_host="127.0.0.1",
            server_port=5560,
            server_timeout_ms=4567,
        )

    client = backend.policy
    assert client.arguments == ("127.0.0.1", 5560, 4567)
    assert client.pings == 1
    backend.reset()
    assert client.resets == 1
    backend.close()
    assert client.closed
