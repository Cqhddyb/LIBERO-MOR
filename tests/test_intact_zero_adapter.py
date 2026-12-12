from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import types
import unittest

import numpy as np


os.environ.setdefault("NUMBA_DISABLE_JIT", "1")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from libero.libero.benchmark.models.intact_zero_adapter import (  # noqa: E402
    DUMMY_LIBERO_ACTION,
    INTACTZeroAdapter,
    _language_from_task_key,
    _validate_junhanpro_code_dir,
)
from libero.libero.benchmark.vla_policy import create_policy  # noqa: E402


class _FakeSubmodule:
    def __init__(self, label: str):
        self.label = label


class _FakeModel:
    def __init__(self):
        self.tasked = True
        self.encoder = _FakeSubmodule("encoder")
        self.predictor = types.SimpleNamespace(norm=_FakeSubmodule("predictor.norm"))
        self.actor = types.SimpleNamespace(trunk=_FakeSubmodule("actor.trunk"))


class INTACTZeroAdapterTest(unittest.TestCase):
    def test_rejects_junhanplus_and_requires_junhanpro(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_plus = Path(tmp) / "junhanplus" / "Libero" / "TD"
            bad_plus.mkdir(parents=True)
            (bad_plus / "policy.py").write_text("", encoding="utf-8")
            (bad_plus / "model.py").write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                _validate_junhanpro_code_dir(bad_plus)

            bad_other = Path(tmp) / "other" / "Libero" / "TD"
            bad_other.mkdir(parents=True)
            (bad_other / "policy.py").write_text("", encoding="utf-8")
            (bad_other / "model.py").write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                _validate_junhanpro_code_dir(bad_other)

    def test_language_normalization_from_task_key(self) -> None:
        self.assertEqual(
            _language_from_task_key(
                "libero_10/KITCHEN_SCENE3_turn_on_the_stove_and_put_the_moka_pot_on_it"
            ),
            "turn on the stove and put the moka pot on it",
        )
        self.assertEqual(
            _language_from_task_key(
                "libero_spatial/pick_up_the_black_bowl_on_the_stove_and_place_it_on_the_plate"
            ),
            "pick up the black bowl on the stove and place it on the plate",
        )

    def test_adapter_orientation_chunking_gripper_and_probe_hooks(self) -> None:
        calls: list[dict[str, object]] = []

        class _FakePolicy:
            def __init__(self, checkpoint, device="cpu", weights="model", anchor=True):
                self.checkpoint = checkpoint
                self.device = device
                self.weights = weights
                self.anchor = anchor
                self.cfg = {
                    "run": "unit-test-run",
                    "actor": "mixer",
                    "visual_ablation": "td_attention_bn",
                    "augment": False,
                    "wz_mode": "free",
                }
                self.spec = types.SimpleNamespace(HORIZON=16, EXECUTE=8, CMD_DIM=7)
                self.model = _FakeModel()
                self.tasks = {
                    "libero_goal/put_the_bowl_on_the_plate": 0,
                    "libero_10/KITCHEN_SCENE3_turn_on_the_stove_and_put_the_moka_pot_on_it": 1,
                }
                self.reset_cmds: list[np.ndarray] = []
                self.observed_cmds: list[np.ndarray] = []

            def reset(self, cmd_home):
                self.reset_cmds.append(np.asarray(cmd_home, dtype=np.float32).copy())

            def clip(self, cmd):
                return np.clip(np.asarray(cmd, dtype=np.float32), -1.0, 1.0)

            def observe(self, cmd):
                self.observed_cmds.append(np.asarray(cmd, dtype=np.float32).copy())

            def predict(self, images, task=None):
                calls.append({"images": images, "task": task})
                plan = np.zeros((16, 7), dtype=np.float32)
                for i in range(16):
                    plan[i, 0] = 0.05 * i
                    plan[i, 6] = 0.2 if (i % 2 == 0) else -0.3
                return plan

        fake_policy_mod = types.ModuleType("policy")
        fake_policy_mod.Policy = _FakePolicy
        fake_torch = types.ModuleType("torch")
        fake_torch.cuda = types.SimpleNamespace(is_available=lambda: False)

        prev_policy = sys.modules.get("policy")
        prev_torch = sys.modules.get("torch")
        prev_bench = os.environ.get("RPWAM_BENCH")
        sys.modules["policy"] = fake_policy_mod
        sys.modules["torch"] = fake_torch
        try:
            with tempfile.TemporaryDirectory() as tmp:
                code_dir = Path(tmp) / "junhanpro" / "Libero" / "TD"
                code_dir.mkdir(parents=True)
                (code_dir / "policy.py").write_text("# stub\n", encoding="utf-8")
                (code_dir / "model.py").write_text("# stub\n", encoding="utf-8")
                ckpt = Path(tmp) / "weights_step_60000.pt"
                ckpt.write_bytes(b"fake")

                wrapped = create_policy(
                    "intact_zero",
                    checkpoint_path=str(ckpt),
                    code_dir=str(code_dir),
                    device="cpu",
                )
                self.assertEqual(wrapped.last_diagnostics["replan_horizon"], 8)
                self.assertFalse(wrapped.last_diagnostics["uses_proprio"])
                self.assertFalse(wrapped.last_diagnostics["uses_language"])

                # Tier 3 probe hooks
                self.assertFalse(wrapped.probe_mode)
                wrapped.set_probe_mode(True)
                self.assertTrue(wrapped.probe_mode)
                mods = wrapped.get_probe_modules()
                self.assertEqual(set(mods.keys()), {"C1", "C2", "C3"})

                # Episode context overrides perturbed language cleanly
                wrapped.set_episode_context(
                    suite="libero_goal",
                    task_id=3,
                    task_name="put_the_bowl_on_the_plate",
                    language_instruction="put the bowl on the plate",
                )
                wrapped.reset()

                agent = np.arange(4 * 4 * 3, dtype=np.uint8).reshape(4, 4, 3)
                wrist = np.arange(4 * 4 * 3, dtype=np.uint8).reshape(4, 4, 3) + 10
                obs = {
                    "agentview_image": agent,
                    "robot0_eye_in_hand_image": wrist,
                }
                actions = [
                    wrapped.predict(obs, "perturbed prompt text!!!", {})
                    for _ in range(9)
                ]
                # 8 steps from first chunk + 1 step triggering second chunk
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[0]["task"], "libero_goal/put_the_bowl_on_the_plate")
                # Agentview must be rotated 180 deg; eye_in_hand unrotated
                np.testing.assert_array_equal(calls[0]["images"]["agentview"], agent[::-1, ::-1])
                np.testing.assert_array_equal(calls[0]["images"]["eye_in_hand"], wrist)
                # Gripper binarized to +1/-1 and fed back to policy.observe()
                self.assertEqual(actions[0][6], 1.0)
                self.assertEqual(actions[1][6], -1.0)
                inner = wrapped.adapter._policy
                np.testing.assert_array_equal(inner.reset_cmds[-1], DUMMY_LIBERO_ACTION)
                self.assertEqual(len(inner.observed_cmds), 9)
                np.testing.assert_array_equal(inner.observed_cmds[0], actions[0])
        finally:
            if prev_policy is None:
                sys.modules.pop("policy", None)
            else:
                sys.modules["policy"] = prev_policy
            if prev_torch is None:
                sys.modules.pop("torch", None)
            else:
                sys.modules["torch"] = prev_torch
            if prev_bench is None:
                os.environ.pop("RPWAM_BENCH", None)
            else:
                os.environ["RPWAM_BENCH"] = prev_bench

    def test_gate02_identifiability_sidecar_loader(self) -> None:
        import json
        from scripts.evaluate_vla import _load_gate02_valid_goals

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "gate02.json"
            p.write_text(
                json.dumps(
                    {
                        "by_variant_id": {
                            "vd2_a": {"valid_goals": [["on", "bowl_1", "plate_1"]]},
                            "vd2_empty": {"valid_goals": []},
                        }
                    }
                ),
                encoding="utf-8",
            )
            loaded = _load_gate02_valid_goals(str(p))
            self.assertEqual(loaded, {"vd2_a": [["on", "bowl_1", "plate_1"]]})


if __name__ == "__main__":
    unittest.main()
