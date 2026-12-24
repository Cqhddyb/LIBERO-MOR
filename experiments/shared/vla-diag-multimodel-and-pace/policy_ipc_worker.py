#!/usr/bin/env python3
"""Isolated Subprocess Policy Worker over Local Unix Socketpair (P0-3, P0-6, P0-7).

Runs in each model's own Python virtual environment (zero simulator / MuJoCo imports, strict
process-level privileged-state isolation) and communicates with the `sim_codex020` evaluator via
an unnamed `socket.socketpair()` file descriptor:

Protocol (newline-delimited JSON header + raw binary RGB frames when stepping):
- Client -> Worker `{"cmd": "reset", "seed": int, "suite": str, "task_name": str, "instruction": str}`
  Worker -> Client `{"ok": true}`
- Client -> Worker `{"cmd": "infer_step", "instruction": str, "eef_pos": [3], "eef_quat": [4], "gripper_qpos": [2]}`
  followed immediately by `256*256*3` bytes (`agentview_image` uint8) + `256*256*3` bytes (`robot0_eye_in_hand_image` uint8).
  Worker -> Client `{"ok": true, "action": [7], "replan_called": bool, "infer_ms": float, "chunk": [[7], ...] | null, "diag": {...}}`
- Client -> Worker `{"cmd": "infer_chunk", ...}` (+ two `256*256*3` uint8 frames)
  Forces a fresh chunk forward pass (used by `PaceClosedLoopControllerAdapter` so queue advancement
  and starvation are controlled strictly on the 20 Hz physical timeline) and returns
  `{"ok": true, "chunk": [[7], ...], "infer_ms": float, "diag": {...}}`.
"""
from __future__ import annotations

from collections import deque
import hashlib
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import time
from typing import Any, Mapping

import numpy as np


from expansion_contract import NATIVE, camera_pair, checked_chunk, tbd_source, verify_snapshot


FRAME_BYTES = 256 * 256 * 3


def sha256_file_prefix(path: Path, max_bytes: int = 64 << 20) -> str:
    h = hashlib.sha256()
    read_tot = 0
    with path.open("rb") as f:
        while read_tot < max_bytes:
            blk = f.read(min(1 << 20, max_bytes - read_tot))
            if not blk:
                break
            h.update(blk)
            read_tot += len(blk)
    return h.hexdigest()


def _read_exact(stream, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            raise EOFError(f"Expected {n} bytes from IPC socket, got {len(buf)}")
        buf.extend(chunk)
    return bytes(buf)


class SubprocessPolicyClient:
    """Evaluator-side IPC client launching an isolated policy worker in its target Python venv."""

    def __init__(
        self,
        *,
        worker_python: str | Path,
        model_id: str,
        checkpoint_path: str | Path,
        gpu_id: int,
        extra_config: Mapping[str, Any] | None = None,
        extra_env: Mapping[str, str] | None = None,
    ):
        self.model_id = str(model_id)
        left, right = socket.socketpair()
        child_env = dict(os.environ)
        child_env["CUDA_VISIBLE_DEVICES"] = str(int(gpu_id))
        child_env["XLA_PYTHON_CLIENT_PREALLOCATE"] = "false"
        child_env["XLA_PYTHON_CLIENT_MEM_FRACTION"] = "0.75"
        xla_flags = child_env.get("XLA_FLAGS", "").strip()
        if "--xla_gpu_autotune_level=0" not in xla_flags:
            child_env["XLA_FLAGS"] = (xla_flags + " --xla_gpu_autotune_level=0").strip()
        if extra_env:
            child_env.update({str(k): str(v) for k, v in extra_env.items()})

        if self.model_id in NATIVE:
            for name in ("LIBERO_CONFIG_PATH", "PYTHONPATH", "PYTHONHOME"):
                child_env.pop(name, None)
            child_env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")

        cfg_json = json.dumps({
            "model_id": self.model_id,
            "checkpoint_path": str(checkpoint_path),
            "extra": dict(extra_config or {}),
        })

        left.settimeout(900)
        self.proc = subprocess.Popen(
            [str(worker_python), str(Path(__file__).resolve()), str(right.fileno()), cfg_json],
            pass_fds=(right.fileno(),),
            env=child_env,
        )
        right.close()
        self._sock = left
        self.io = left.makefile("rwb")
        banner_line = self.io.readline()
        if not banner_line:
            rc = self.proc.poll()
            raise RuntimeError(f"Policy worker for {self.model_id} exited during startup (rc={rc})")
        banner = json.loads(banner_line.decode("utf-8"))
        if not banner.get("ok"):
            raise RuntimeError(f"Policy worker startup error for {self.model_id}: {banner}")
        self.worker_info: dict[str, Any] = banner["info"]

    def _send_json(self, obj: Mapping[str, Any]) -> None:
        self.io.write(json.dumps(obj, allow_nan=False).encode("utf-8") + b"\n")
        self.io.flush()

    def reset(self, *, seed: int, suite: str = "", task_name: str = "", instruction: str = "") -> None:
        self._send_json({
            "cmd": "reset",
            "seed": int(seed),
            "suite": "" if self.model_id in NATIVE else str(suite),
            "task_name": "" if self.model_id in NATIVE else str(task_name),
            "instruction": str(instruction),
        })
        resp = json.loads(self.io.readline().decode("utf-8"))
        if not resp.get("ok"):
            raise RuntimeError(f"Policy reset failed ({self.model_id}): {resp}")

    def infer_step(self, policy_obs: Mapping[str, Any]) -> dict[str, Any]:
        self._send_json({
            "cmd": "infer_step",
            "instruction": str(policy_obs["instruction"]),
            "eef_pos": np.asarray(policy_obs.get("robot0_eef_pos", np.zeros(3)), dtype=np.float64).tolist(),
            "eef_quat": np.asarray(policy_obs.get("robot0_eef_quat", np.array([0, 0, 0, 1])), dtype=np.float64).tolist(),
            "gripper_qpos": np.asarray(policy_obs.get("robot0_gripper_qpos", np.zeros(2)), dtype=np.float64).tolist(),
        })
        ext = np.ascontiguousarray(policy_obs["agentview_image"], dtype=np.uint8)
        wri = np.ascontiguousarray(policy_obs["robot0_eye_in_hand_image"], dtype=np.uint8)
        assert ext.shape == (256, 256, 3) and wri.shape == (256, 256, 3)
        self.io.write(ext.tobytes())
        self.io.write(wri.tobytes())
        self.io.flush()
        resp = json.loads(self.io.readline().decode("utf-8"))
        if not resp.get("ok"):
            raise RuntimeError(f"Policy infer_step failed ({self.model_id}): {resp}")
        return resp

    def infer_chunk(self, policy_obs: Mapping[str, Any]) -> tuple[np.ndarray, float]:
        self._send_json({
            "cmd": "infer_chunk",
            "instruction": str(policy_obs["instruction"]),
            "eef_pos": np.asarray(policy_obs.get("robot0_eef_pos", np.zeros(3)), dtype=np.float64).tolist(),
            "eef_quat": np.asarray(policy_obs.get("robot0_eef_quat", np.array([0, 0, 0, 1])), dtype=np.float64).tolist(),
            "gripper_qpos": np.asarray(policy_obs.get("robot0_gripper_qpos", np.zeros(2)), dtype=np.float64).tolist(),
            "executed_since_last": list(policy_obs.get("_executed_since_last", ())),
        })
        ext = np.ascontiguousarray(policy_obs["agentview_image"], dtype=np.uint8)
        wri = np.ascontiguousarray(policy_obs["robot0_eye_in_hand_image"], dtype=np.uint8)
        self.io.write(ext.tobytes())
        self.io.write(wri.tobytes())
        self.io.flush()
        resp = json.loads(self.io.readline().decode("utf-8"))
        if not resp.get("ok"):
            raise RuntimeError(f"Policy infer_chunk failed ({self.model_id}): {resp}")
        return np.asarray(resp["chunk"], dtype=np.float32), float(resp["infer_ms"])

    def close(self) -> None:
        if self.io.closed:
            return
        # The worker flushes an ACK. Closing our reader first can turn a good run
        # into a BrokenPipeError in the worker's buffered writer at shutdown.
        try:
            with self._sock, self.io:
                self._sock.settimeout(10)
                self._send_json({"cmd": "close"})
                ack = self.io.readline()
                if not ack or json.loads(ack).get("ok") is not True:
                    raise RuntimeError(f"Missing policy shutdown ACK ({self.model_id})")
        finally:
            try:
                rc = self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
                raise
        if rc != 0:
            raise RuntimeError(f"Policy worker {self.model_id} exited with rc={rc}")


# ===========================================================================
# Worker-side Model Backends (No MuJoCo / No Simulator Imported)
# ===========================================================================


def _quat2axisangle(quat: np.ndarray) -> np.ndarray:
    q = np.asarray(quat, dtype=np.float64).reshape(-1).copy()
    if q.size < 4:
        return np.zeros(3, dtype=np.float32)
    q[3] = np.clip(q[3], -1.0, 1.0)
    den = np.sqrt(max(0.0, 1.0 - q[3] * q[3]))
    if den < 1e-8:
        return np.zeros(3, dtype=np.float32)
    return ((q[:3] * 2.0 * np.arccos(q[3])) / den).astype(np.float32)


def _state8(eef_pos, eef_quat, gripper_qpos) -> np.ndarray:
    pos = np.asarray(eef_pos, dtype=np.float32).reshape(3)
    quat = np.asarray(eef_quat, dtype=np.float32).reshape(4)
    gr = np.asarray(gripper_qpos, dtype=np.float32).reshape(2)
    aa = np.zeros(3, dtype=np.float32) if float(np.linalg.norm(quat)) < 1e-8 else _quat2axisangle(quat)
    return np.concatenate([pos, aa, gr], axis=0).astype(np.float32)


class _WorkerBackendBase:
    replan_horizon: int = 8
    native_chunk_size: int = 8

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        raise NotImplementedError

    def predict_replan_chunk(
        self,
        ext_rgb: np.ndarray,
        wrist_rgb: np.ndarray,
        eef_pos: np.ndarray,
        eef_quat: np.ndarray,
        gripper_qpos: np.ndarray,
        instruction: str,
    ) -> np.ndarray:
        """Return `(H_exec, 7)` float32 action chunk ready for LIBERO env.step()."""
        raise NotImplementedError

    def post_step_feedback(self, executed_action: np.ndarray) -> None:
        pass

    def metadata(self) -> dict[str, Any]:
        return {"replan_horizon": self.replan_horizon, "native_chunk_size": self.native_chunk_size}


class _IntactZeroWorkerBackend(_WorkerBackendBase):
    def __init__(self, ckpt_path: str, extra: Mapping[str, Any]):
        repo_root = Path(extra["repo_root"])
        sys.path.insert(0, str(repo_root))
        from libero.libero.benchmark.models.intact_zero_adapter import INTACTZeroAdapter

        self.adapter = INTACTZeroAdapter(
            checkpoint_path=ckpt_path,
            code_dir=extra["code_dir"],
            device="cuda:0",
            replan_steps=int(extra.get("replan_horizon", 8)),
        )
        self.replan_horizon = int(self.adapter.replan_steps)
        self.native_chunk_size = int(self.adapter._horizon)

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        import torch

        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        self.adapter.set_episode_context(suite=suite, task_name=task_name, language_instruction=instruction)
        self.adapter.reset()

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction) -> np.ndarray:
        from libero.libero.benchmark.vla_adapters import make_vla_observation

        obs = make_vla_observation(
            {"agentview_image": ext_rgb, "robot0_eye_in_hand_image": wrist_rgb},
            instruction,
        )
        plan = self.adapter.predict_chunk(obs)[: self.replan_horizon]
        out = []
        for row in plan:
            act = np.asarray(self.adapter._policy.clip(row), dtype=np.float32).copy()
            act[6] = 1.0 if float(act[6]) > 0.0 else -1.0
            out.append(act)
        return np.stack(out, axis=0)

    def post_step_feedback(self, executed_action: np.ndarray) -> None:
        self.adapter._policy.observe(np.asarray(executed_action, dtype=np.float32))


class _LeRobotPolicyWorkerBackend(_WorkerBackendBase):
    """Supports LeRobot >= 0.4 checkpoints: `smolvla` (`lerobot/smolvla_libero`), `pi05` (`lerobot/pi05_libero_finetuned`), and `tbdvla` (`sean1295/tbdvla_libero`)."""

    def __init__(self, model_id: str, ckpt_path: str, extra: Mapping[str, Any]):
        import torch
        if extra.get("custom_lerobot_repo"):
            sys.path.insert(0, str(extra["custom_lerobot_repo"]))
            src_sub = Path(extra["custom_lerobot_repo"]) / "src"
            if src_sub.is_dir():
                sys.path.insert(0, str(src_sub))

        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.factory import get_policy_class, make_pre_post_processors

        self.model_id = model_id
        self.ckpt_dir = Path(ckpt_path).resolve()
        self.device = torch.device("cuda:0")
        cfg = PreTrainedConfig.from_pretrained(str(self.ckpt_dir))
        if hasattr(cfg, "load_vlm_weights"):
            cfg.load_vlm_weights = False
        policy_cls = get_policy_class(cfg.type)
        self.model = policy_cls.from_pretrained(str(self.ckpt_dir), config=cfg)
        self.model.to(self.device)
        self.model.eval()
        self.preprocessor, self.postprocessor = make_pre_post_processors(
            policy_cfg=self.model.config,
            pretrained_path=str(self.ckpt_dir),
        )
        self.native_chunk_size = int(
            getattr(self.model.config, "chunk_size", None)
            or getattr(self.model.config, "n_action_steps", 10)
        )
        default_h = 5 if model_id == "pi05" else int(getattr(self.model.config, "n_action_steps", 10))
        self.replan_horizon = int(extra.get("replan_horizon", default_h))
        self.image_keys = list(getattr(self.model.config, "image_features", {}).keys())
        self.flip_180 = bool(extra.get("flip_180", True))

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        import torch

        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        self.model.reset()

    def _unwrap(self, out: Any) -> np.ndarray:
        if isinstance(out, Mapping):
            out = out.get("action", next(iter(out.values())))
        if hasattr(out, "detach"):
            return out.detach().float().cpu().numpy()
        return np.asarray(out, dtype=np.float32)

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction) -> np.ndarray:
        import torch

        img1 = np.ascontiguousarray(ext_rgb[::-1, ::-1]) if self.flip_180 else np.ascontiguousarray(ext_rgb)
        img2 = np.ascontiguousarray(wrist_rgb[::-1, ::-1]) if self.flip_180 else np.ascontiguousarray(wrist_rgb)
        st8 = _state8(eef_pos, eef_quat, gripper_qpos)

        t1 = torch.from_numpy(img1).permute(2, 0, 1).float().div_(255.0)
        t2 = torch.from_numpy(img2).permute(2, 0, 1).float().div_(255.0)
        st = torch.from_numpy(st8).float()

        # Match exact LeRobot image feature key names (`image`/`image2`, `camera1`/`camera2`, plus any `empty_camera_*`)
        k_ext = "observation.images.image"
        k_wri = "observation.images.image2"
        non_empty_img_keys = [k for k in self.image_keys if "empty_camera" not in k]
        empty_img_keys = [k for k in self.image_keys if "empty_camera" in k]
        if non_empty_img_keys:
            k_ext = non_empty_img_keys[0]
            if len(non_empty_img_keys) >= 2:
                k_wri = non_empty_img_keys[1]

        raw_batch: dict[str, Any] = {
            k_ext: t1,
            k_wri: t2,
            "observation.state": st,
            "task": str(instruction),
        }
        for ek in empty_img_keys:
            feat = getattr(self.model.config, "image_features", {}).get(ek)
            shp = tuple(getattr(feat, "shape", (3, 224, 224)))
            raw_batch[ek] = torch.zeros(shp, dtype=torch.float32)
        batch = self.preprocessor(raw_batch)
        with torch.inference_mode():
            if hasattr(self.model, "predict_action_chunk"):
                chunk_t = self.model.predict_action_chunk(batch)
                h = min(int(chunk_t.shape[1]), self.replan_horizon)
                rows = []
                for i in range(h):
                    step_a = self.postprocessor(chunk_t[:, i, :])
                    arr = np.asarray(self._unwrap(step_a), dtype=np.float32).reshape(-1)[:7]
                    rows.append(np.clip(arr, -1.0, 1.0))
                return np.stack(rows, axis=0)
            # Fallback if model only exposes select_action via internal queue
            self.model.reset()
            rows = []
            for _ in range(self.replan_horizon):
                step_a = self.postprocessor(self.model.select_action(batch))
                arr = np.asarray(self._unwrap(step_a), dtype=np.float32).reshape(-1)[:7]
                rows.append(np.clip(arr, -1.0, 1.0))
            return np.stack(rows, axis=0)


class _OpenVLAOFTWorkerBackend(_WorkerBackendBase):
    def __init__(self, ckpt_path: str, extra: Mapping[str, Any]):
        repo_root = Path(extra["repo_root"])
        sys.path.insert(0, str(repo_root))
        from libero.libero.benchmark.vla_adapters import OpenVLAOFTAdapter, _image_from_observation, _libero_state

        self._oft_repo = str(extra["oft_repo"])
        self._ckpt_path = str(ckpt_path)
        self.replan_horizon = int(extra.get("replan_horizon", 8))
        self.native_chunk_size = 8
        self._image_fn = _image_from_observation
        self._state_fn = _libero_state
        self._OpenVLAOFTAdapter = OpenVLAOFTAdapter
        self.adapter = OpenVLAOFTAdapter(
            model_path=self._ckpt_path,
            suite="libero_spatial",
            repo_path=self._oft_repo,
            device="cuda:0",
            num_open_loop_steps=self.replan_horizon,
        )

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        import torch

        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        if suite:
            avail = set(getattr(self.adapter.model, "norm_stats", {}).keys())
            if suite in avail:
                self.adapter.unnorm_key = suite
                self.adapter.cfg.unnorm_key = suite
            elif f"{suite}_no_noops" in avail:
                self.adapter.unnorm_key = f"{suite}_no_noops"
                self.adapter.cfg.unnorm_key = f"{suite}_no_noops"
        self.adapter.reset()

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction) -> np.ndarray:
        import torch
        from libero.libero.benchmark.vla_adapters import make_vla_observation

        obs = make_vla_observation(
            {
                "agentview_image": ext_rgb,
                "robot0_eye_in_hand_image": wrist_rgb,
                "robot0_eef_pos": eef_pos,
                "robot0_eef_quat": eef_quat,
                "robot0_gripper_qpos": gripper_qpos,
            },
            instruction,
        )
        policy_obs = {
            "full_image": self._image_fn(obs, wrist=False),
            "wrist_image": self._image_fn(obs, wrist=True),
            "state": self._state_fn(obs),
        }
        with torch.inference_mode():
            actions = self.adapter._get_action(
                self.adapter.cfg,
                self.adapter.model,
                policy_obs,
                obs.language,
                processor=self.adapter.processor,
                action_head=self.adapter.action_head,
                proprio_projector=self.adapter.proprio_projector,
                noisy_action_projector=self.adapter.noisy_action_projector,
                use_film=self.adapter.cfg.use_film,
            )
        out = []
        for a in list(actions)[: self.replan_horizon]:
            if hasattr(a, "detach"):
                a = a.detach().cpu().numpy()
            arr = np.asarray(a, dtype=np.float32).reshape(-1)[:7].copy()
            arr = self.adapter._normalize_gripper_action(arr, binarize=True)
            arr = self.adapter._invert_gripper_action(arr)
            out.append(np.clip(arr, -1.0, 1.0).astype(np.float32))
        return np.stack(out, axis=0)


class _CogACTWorkerBackend(_WorkerBackendBase):
    def __init__(self, ckpt_path: str, extra: Mapping[str, Any]):
        repo_root = Path(extra["repo_root"])
        sys.path.insert(0, str(repo_root))
        from libero.libero.benchmark.models.dexbotic_cogact_adapter import DexboticCogACTBackend

        self.replan_horizon = int(extra.get("replan_horizon", 16))
        self.native_chunk_size = 16
        self.backend = DexboticCogACTBackend(
            ckpt_path,
            device="cuda:0",
            repo_path=str(extra["dexbotic_repo"]),
            replan_steps=self.replan_horizon,
            gripper_mode=str(extra.get("gripper_mode", "native")),
        )

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        import torch

        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        self.backend.reset()

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction) -> np.ndarray:
        from libero.libero.benchmark.vla_adapters import make_vla_observation

        self.backend._actions.clear()
        obs = make_vla_observation(
            {"agentview_image": ext_rgb, "robot0_eye_in_hand_image": wrist_rgb},
            instruction,
        )
        first = self.backend.predict(obs)
        rem = list(self.backend._actions)
        self.backend._actions.clear()
        return np.stack([first, *rem], axis=0).astype(np.float32)


class _GR00TWorkerBackend(_WorkerBackendBase):
    """Official GR00T-N1.7-LIBERO multi-suite worker (lazily caches per-suite Gr00tPolicy on 24GB GPU)."""

    def __init__(self, ckpt_path: str, extra: Mapping[str, Any]):
        repo_root = Path(extra["repo_root"])
        sys.path.insert(0, str(repo_root))
        from libero.libero.benchmark.models.groot_adapter import _GR00TBackend

        self._cls = _GR00TBackend
        self._ckpt_root = str(ckpt_path)
        self._groot_repo = str(extra["groot_repo"])
        self.replan_horizon = int(extra.get("replan_horizon", 8))
        self.native_chunk_size = 16
        self._current_suite: str | None = None
        self.backend: Any = None
        self._switch_suite("libero_spatial")

    def _switch_suite(self, suite: str) -> None:
        if suite == self._current_suite and self.backend is not None:
            return
        import gc
        import torch

        if self.backend is not None:
            self.backend.close()
            self.backend = None
            gc.collect()
            torch.cuda.empty_cache()
        self.backend = self._cls(
            self._ckpt_root,
            repo_path=self._groot_repo,
            suite=suite,
            device="cuda:0",
            num_open_loop_steps=self.replan_horizon,
        )
        self._current_suite = suite

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        if suite:
            self._switch_suite(suite)
        self.backend.set_seed(seed)
        self.backend.reset()

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction) -> np.ndarray:
        from libero.libero.benchmark.vla_adapters import make_vla_observation

        self.backend._actions.clear()
        obs = make_vla_observation(
            {
                "agentview_image": ext_rgb,
                "robot0_eye_in_hand_image": wrist_rgb,
                "robot0_eef_pos": eef_pos,
                "robot0_eef_quat": eef_quat,
                "robot0_gripper_qpos": gripper_qpos,
            },
            instruction,
        )
        first = self.backend.predict(obs)
        rem = list(self.backend._actions)
        self.backend._actions.clear()
        return np.stack([first, *rem], axis=0).astype(np.float32)


class _UniVLAWorkerBackend(_WorkerBackendBase):
    """Official UniVLA per-suite LIBERO checkpoint worker (`replan_horizon=1`, 12-step action decoder)."""

    def __init__(self, ckpt_path: str, extra: Mapping[str, Any]):
        repo_root = Path(extra["repo_root"])
        sys.path.insert(0, str(repo_root))
        from libero.libero.benchmark.models.univla_adapter import _UniVLABackend

        self._cls = _UniVLABackend
        self._ckpt_root = str(ckpt_path)
        self._univla_repo = str(extra["univla_repo"])
        self.replan_horizon = 1
        self.native_chunk_size = 12
        self._current_suite: str | None = None
        self.backend: Any = None
        self._switch_suite("libero_spatial")

    def _switch_suite(self, suite: str) -> None:
        if suite == self._current_suite and self.backend is not None:
            return
        import gc
        import torch

        if self.backend is not None:
            self.backend.close()
            self.backend = None
            gc.collect()
            torch.cuda.empty_cache()
        self.backend = self._cls(
            self._ckpt_root,
            repo_path=self._univla_repo,
            suite=suite,
            device="cuda:0",
        )
        self._current_suite = suite

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        import torch

        if suite:
            self._switch_suite(suite)
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        self.backend.reset()

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction) -> np.ndarray:
        from libero.libero.benchmark.vla_adapters import make_vla_observation

        obs = make_vla_observation({"agentview_image": ext_rgb}, instruction)
        act = self.backend.predict(obs)
        return np.asarray(act, dtype=np.float32).reshape(1, 7)


class _TBDWorkerBackend(_WorkerBackendBase):
    """Pinned TBD fork, strict LIBERO weights and the checkpoint's own 12-step decoder."""
    def __init__(self, ckpt_path, extra):
        self.revision = verify_snapshot(ckpt_path, "tbd")
        verify_snapshot(extra["backbone_assets"], "qwen")
        sys.path[:0] = [str(tbd_source(extra["custom_lerobot_repo"])), str(Path(__file__).resolve().parents[3])]
        from benchmark_plugins.tbdvla import TBDPolicy
        self.adapter = TBDPolicy(ckpt_path, backbone_assets=extra["backbone_assets"])
        cfg = self.adapter.policy.config
        self.native_chunk_size, self.replan_horizon = cfg.chunk_size, cfg.n_action_steps
        if (cfg.chunk_size, cfg.n_action_steps, cfg.n_diffusion_steps, cfg.latency_timestep,
            cfg.max_task_tokens, cfg.precision, cfg.attn_implementation) != (16, 12, 2, 0, 64, "bfloat16", "sdpa"):
            raise ValueError("Unexpected saved TBD execution contract")
        self.tokenizer = self.adapter.policy.model.processor.tokenizer

    def reset(self, *, seed, **_):
        random.seed(seed)
        np.random.seed(seed)
        self.adapter.torch.manual_seed(seed)
        self.adapter.reset()

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction):
        text = instruction.lower().strip().replace("_", " ")
        if len(self.tokenizer.encode(text, add_special_tokens=False)) > 64:
            raise ValueError("TBD task token truncation")
        # LiberoProcessorStep inside TBDPolicy performs both RGB flips and state conversion.
        x = self.adapter.predict_chunk(
            {"agentview_image": ext_rgb, "robot0_eye_in_hand_image": wrist_rgb}, instruction,
            {"robot0_eef_pos": eef_pos, "robot0_eef_quat": eef_quat, "robot0_gripper_qpos": gripper_qpos})
        return checked_chunk(x, self.replan_horizon)


class _MolmoAct2WorkerBackend(_WorkerBackendBase):
    """Official MolmoAct2-LIBERO continuous-action checkpoint backend."""

    def __init__(self, ckpt_path: str, extra: Mapping[str, Any]):
        self.revision = verify_snapshot(ckpt_path, "molmo")
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self.device = torch.device("cuda:0")
        self.ckpt_dir = Path(ckpt_path).resolve()
        self.processor = AutoProcessor.from_pretrained(
            str(self.ckpt_dir), trust_remote_code=True, local_files_only=True
        )
        dtype_name = str(extra.get("dtype", "float32")).lower()
        if dtype_name not in {"bf16", "bfloat16", "float32"}:
            raise ValueError("Invalid MolmoAct2 dtype")
        dtype = torch.bfloat16 if dtype_name in {"bf16", "bfloat16"} else torch.float32
        self.model = AutoModelForImageTextToText.from_pretrained(
            str(self.ckpt_dir),
            trust_remote_code=True, local_files_only=True, use_safetensors=True,
            dtype=dtype,
        ).to(self.device).eval()
        self.native_chunk_size = 10
        self.replan_horizon = int(extra.get("replan_horizon", 10))
        self.num_steps = int(extra.get("num_steps", 10))
        self.enable_cuda_graph = bool(extra.get("enable_cuda_graph", False))
        if self.replan_horizon != 10 or self.num_steps != 10 or self.enable_cuda_graph:
            raise ValueError("MolmoAct2 expansion uses native 10/10, ten denoising steps, no CUDA graph")
        self.dtype = dtype

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        import torch

        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)

    def predict_replan_chunk(
        self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction
    ) -> np.ndarray:
        import torch

        state = _state8(eef_pos, eef_quat, gripper_qpos)
        with torch.inference_mode():
            autocast = (
                torch.autocast(device_type="cuda", dtype=self.dtype)
                if self.dtype == torch.bfloat16
                else torch.autocast(device_type="cuda", enabled=False)
            )
            with autocast:
                result = self.model.predict_action(
                    processor=self.processor,
                    images=camera_pair(ext_rgb, wrist_rgb),
                    task=str(instruction),
                    state=state,
                    norm_tag="libero",
                    inference_action_mode="continuous",
                    enable_depth_reasoning=False,
                    num_steps=self.num_steps,
                    normalize_language=True,
                    enable_cuda_graph=self.enable_cuda_graph,
                )

        actions = getattr(result, "actions", result)
        if hasattr(actions, "detach"):
            actions = actions.detach().float().cpu().numpy()
        return checked_chunk(actions, self.native_chunk_size)


class _OpenPIJAXWorkerBackend(_WorkerBackendBase):
    """Official OpenPI `pi0_fast_libero` & `pi05_libero` JAX/Flax worker."""

    def __init__(self, model_id: str, ckpt_path: str, extra: Mapping[str, Any]):
        import datetime
        import types

        if not hasattr(datetime, "UTC"):
            datetime.UTC = datetime.timezone.utc  # type: ignore[attr-defined]
        openpi_src = Path(extra["openpi_repo"]).resolve()
        for sub in (openpi_src / "src", openpi_src / "packages" / "openpi-client" / "src"):
            if sub.is_dir() and str(sub) not in sys.path:
                sys.path.insert(0, str(sub))
        for mod_name in (
            "lerobot",
            "lerobot.common",
            "lerobot.common.datasets",
            "lerobot.common.datasets.lerobot_dataset",
        ):
            sys.modules.setdefault(mod_name, types.ModuleType(mod_name))

        import jax
        import jax.numpy as jnp
        from openpi import transforms as _transforms
        from openpi.models import model as _model
        from openpi.policies import policy as _policy
        from openpi.training import checkpoints as _checkpoints
        from openpi.training import config as training_config

        self._jax = jax
        self.model_id = model_id
        ckpt = Path(ckpt_path).resolve()
        cfg_name = str(extra.get("openpi_config_name", "pi05_libero" if model_id == "pi05" else "pi0_fast_libero"))
        cfg = training_config.get_config(cfg_name)
        model = cfg.model.load(_model.restore_params(ckpt / "params", dtype=jnp.bfloat16))
        data_config = cfg.data.create(cfg.assets_dirs, cfg.model)
        norm_stats = _checkpoints.load_norm_stats(ckpt / "assets", data_config.asset_id)
        use_quantiles = False if model_id == "pi0_fast" else bool(getattr(data_config, "use_quantile_norm", True))
        self.policy = _policy.Policy(
            model,
            transforms=[
                _transforms.InjectDefaultPrompt(None),
                *data_config.data_transforms.inputs,
                _transforms.Normalize(norm_stats, use_quantiles=use_quantiles),
                *data_config.model_transforms.inputs,
            ],
            output_transforms=[
                *data_config.model_transforms.outputs,
                _transforms.Unnormalize(norm_stats, use_quantiles=use_quantiles),
                *data_config.data_transforms.outputs,
            ],
            metadata=cfg.policy_metadata,
        )
        self.native_chunk_size = 10
        default_h = 5 if model_id == "pi05" else 10
        self.replan_horizon = int(extra.get("replan_horizon", default_h))
        self._rng = jax.random.key(0)

    def reset(self, *, seed: int, suite: str, task_name: str, instruction: str) -> None:
        random.seed(seed)
        np.random.seed(seed)
        self._rng = self._jax.random.key(int(seed))
        if hasattr(self.policy, "_rng"):
            self.policy._rng = self._jax.random.key(int(seed))

    def predict_replan_chunk(self, ext_rgb, wrist_rgb, eef_pos, eef_quat, gripper_qpos, instruction) -> np.ndarray:
        st8 = _state8(eef_pos, eef_quat, gripper_qpos)
        element = {
            "observation/image": np.ascontiguousarray(ext_rgb[::-1, ::-1]),
            "observation/wrist_image": np.ascontiguousarray(wrist_rgb[::-1, ::-1]),
            "observation/state": st8,
            "prompt": str(instruction),
        }
        out = self.policy.infer(element)
        raw = np.asarray(out["actions"], dtype=np.float32)
        return np.clip(raw[: self.replan_horizon, :7], -1.0, 1.0)


def _sync_accelerator() -> None:
    if "torch" in sys.modules:
        import torch

        if torch.cuda.is_available():
            torch.cuda.synchronize()


def _instantiate_worker_backend(model_id: str, ckpt_path: str, extra: Mapping[str, Any]) -> _WorkerBackendBase:
    if model_id == "intact_zero":
        return _IntactZeroWorkerBackend(ckpt_path, extra)
    if model_id == "pi05" and (Path(ckpt_path) / "params").is_dir():
        return _OpenPIJAXWorkerBackend(model_id, ckpt_path, extra)
    if model_id == "tbdvla":
        return _TBDWorkerBackend(ckpt_path, extra)
    if model_id in ("smolvla", "pi05"):
        return _LeRobotPolicyWorkerBackend(model_id, ckpt_path, extra)
    if model_id == "openvla_oft":
        return _OpenVLAOFTWorkerBackend(ckpt_path, extra)
    if model_id == "cogact":
        return _CogACTWorkerBackend(ckpt_path, extra)
    if model_id == "groot_n1":
        return _GR00TWorkerBackend(ckpt_path, extra)
    if model_id == "univla":
        return _UniVLAWorkerBackend(ckpt_path, extra)
    if model_id == "molmoact2_libero":
        return _MolmoAct2WorkerBackend(ckpt_path, extra)
    if model_id == "pi0_fast":
        return _OpenPIJAXWorkerBackend(model_id, ckpt_path, extra)
    raise ValueError(f"Unsupported worker model_id: {model_id!r}")


def _worker_main(fd: int, cfg_json: str) -> int:
    cfg = json.loads(cfg_json)
    model_id = str(cfg["model_id"])
    ckpt_path = str(cfg["checkpoint_path"])
    extra = dict(cfg.get("extra", {}))
    if model_id == "molmoact2_libero" and extra.get("dependency_dir"):
        sys.path.insert(0, str(Path(extra["dependency_dir"]).resolve(strict=True)))
    # Prevent any transitive `libero` package `__init__.py` from prompting on stdin when `LIBERO_CONFIG_PATH` is unset
    if "LIBERO_CONFIG_PATH" not in os.environ:
        import tempfile

        _cfg_dir = Path(tempfile.gettempdir()) / "vla_diag_worker_libero_cfg"
        _cfg_dir.mkdir(parents=True, exist_ok=True)
        _cfg_yaml = _cfg_dir / "config.yaml"
        if not _cfg_yaml.is_file():
            _cfg_yaml.write_text("benchmark_root: /nonexistent\nbddl_files: /nonexistent\ninit_states: /nonexistent\nassets: /nonexistent\ndatasets: /nonexistent\n", encoding="utf-8")
        os.environ["LIBERO_CONFIG_PATH"] = str(_cfg_dir)

    with socket.socket(fileno=fd) as sock, sock.makefile("rwb") as io:
        def _reply(obj: Mapping[str, Any]) -> None:
            io.write(json.dumps(obj, allow_nan=False).encode("utf-8") + b"\n")
            io.flush()

        try:
            # Ensure ZERO simulator modules are imported inside the policy worker
            assert "mujoco" not in sys.modules and "robosuite" not in sys.modules
            backend = _instantiate_worker_backend(model_id, ckpt_path, extra)

            # Warmup 2 forward passes so JIT / CUDA kernels / autotuners stabilize before Pace timing
            dummy_img = np.full((256, 256, 3), 128, dtype=np.uint8)
            dummy_pos = np.zeros(3, dtype=np.float32)
            dummy_quat = np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float32)
            dummy_grip = np.zeros(2, dtype=np.float32)
            backend.reset(
                seed=0,
                suite="libero_spatial",
                task_name="pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate",
                instruction="pick up the black bowl from table center and place it on the plate",
            )
            for _ in range(2):
                _ = backend.predict_replan_chunk(
                    dummy_img, dummy_img, dummy_pos, dummy_quat, dummy_grip,
                    "pick up the black bowl from table center and place it on the plate",
                )
            _sync_accelerator()
            backend.reset(
                seed=0,
                suite="libero_spatial",
                task_name="pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate",
                instruction="pick up the black bowl from table center and place it on the plate",
            )

            gpu_name = "CUDA_GPU"
            if "torch" in sys.modules:
                import torch

                if torch.cuda.is_available():
                    gpu_name = torch.cuda.get_device_name(0)

            if model_id in NATIVE:
                modules = sorted(set(sys.modules).intersection({"libero", "mujoco", "robosuite"}))
                if modules:
                    raise RuntimeError(f"Simulator in policy process: {modules}")
            _reply({
                "ok": True,
                "info": {
                    "model_id": model_id,
                    "gpu_name": gpu_name,
                    "mujoco_imported_in_worker": ("mujoco" in sys.modules),
                    **backend.metadata(),
                    **({"revision": backend.revision, "simulator_modules": modules} if model_id in NATIVE else {}),
                },
            })
        except Exception as exc:
            _reply({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            return 1

        action_queue: deque[np.ndarray] = deque()
        while True:
            line = io.readline()
            if not line:
                break
            req = json.loads(line.decode("utf-8"))
            cmd = req.get("cmd")
            if cmd == "close":
                _reply({"ok": True})
                break
            if cmd == "reset":
                action_queue.clear()
                backend.reset(
                    seed=int(req["seed"]),
                    suite=str(req.get("suite", "")),
                    task_name=str(req.get("task_name", "")),
                    instruction=str(req.get("instruction", "")),
                )
                _reply({"ok": True})
                continue

            if cmd in ("infer_step", "infer_chunk"):
                ext_rgb = np.frombuffer(_read_exact(io, FRAME_BYTES), dtype=np.uint8).reshape(256, 256, 3)
                wrist_rgb = np.frombuffer(_read_exact(io, FRAME_BYTES), dtype=np.uint8).reshape(256, 256, 3)
                eef_pos = np.asarray(req["eef_pos"], dtype=np.float32)
                eef_quat = np.asarray(req["eef_quat"], dtype=np.float32)
                grip = np.asarray(req["gripper_qpos"], dtype=np.float32)
                instr = str(req["instruction"])

                if cmd == "infer_chunk":
                    action_queue.clear()
                    for prev_act in req.get("executed_since_last", ()):
                        backend.post_step_feedback(np.asarray(prev_act, dtype=np.float32))
                    _sync_accelerator()
                    t0 = time.perf_counter_ns()
                    chunk = backend.predict_replan_chunk(ext_rgb, wrist_rgb, eef_pos, eef_quat, grip, instr)
                    _sync_accelerator()
                    infer_ms = (time.perf_counter_ns() - t0) / 1e6
                    _reply({
                        "ok": True,
                        "chunk": chunk.tolist(),
                        "infer_ms": round(infer_ms, 4),
                    })
                else:
                    replan_called = False
                    infer_ms = 0.0
                    chunk_list = None
                    if not action_queue:
                        replan_called = True
                        _sync_accelerator()
                        t0 = time.perf_counter_ns()
                        chunk = backend.predict_replan_chunk(ext_rgb, wrist_rgb, eef_pos, eef_quat, grip, instr)
                        _sync_accelerator()
                        infer_ms = (time.perf_counter_ns() - t0) / 1e6
                        chunk_list = chunk.tolist()
                        for row in chunk:
                            action_queue.append(np.asarray(row, dtype=np.float32).copy())
                    act = action_queue.popleft()
                    backend.post_step_feedback(act)
                    _reply({
                        "ok": True,
                        "action": act.tolist(),
                        "replan_called": replan_called,
                        "infer_ms": round(infer_ms, 4),
                        "chunk": chunk_list,
                        "queue_remaining": len(action_queue),
                    })
                continue

            _reply({"ok": False, "error": f"Unknown cmd: {cmd!r}"})
    return 0


if __name__ == "__main__":
    raise SystemExit(_worker_main(int(sys.argv[1]), sys.argv[2]))
