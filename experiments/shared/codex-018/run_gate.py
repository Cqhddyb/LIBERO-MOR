"""Run the reproducible pi0.5 interface and zero-intervention gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np


def seed_all(seed: int) -> None:
    import torch

    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def observation(seed: int) -> SimpleNamespace:
    rng = np.random.default_rng(seed)
    external = rng.integers(0, 256, size=(256, 256, 3), dtype=np.uint8)
    wrist = rng.integers(0, 256, size=(256, 256, 3), dtype=np.uint8)
    proprio = {
        "robot0_eef_pos": np.asarray([0.10, -0.04, 0.22], dtype=np.float32),
        "robot0_eef_quat": np.asarray([0.0, 0.0, 0.0, 1.0], dtype=np.float32),
        "robot0_gripper_qpos": np.asarray([0.02, 0.02], dtype=np.float32),
    }
    return SimpleNamespace(
        images={"agentview_image": external, "robot0_eye_in_hand_image": wrist},
        proprioception=proprio,
        language="put the object in the basket",
        raw=None,
    )


def clone_with_state(obs: SimpleNamespace, state_zero: bool) -> SimpleNamespace:
    prop = {k: np.array(v, copy=True) for k, v in obs.proprioception.items()}
    if state_zero:
        for value in prop.values():
            value[...] = 0.0
    return SimpleNamespace(
        images={k: np.array(v, copy=True) for k, v in obs.images.items()},
        proprioception=prop,
        language=obs.language,
        raw=None,
    )


def clone_with_view(obs: SimpleNamespace, view: str) -> SimpleNamespace:
    out = clone_with_state(obs, False)
    out.images[view][...] = 0
    return out


def digest_array(value: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def diff_arrays(left: np.ndarray, right: np.ndarray) -> float:
    return float(np.max(np.abs(np.asarray(left, dtype=np.float64) - np.asarray(right, dtype=np.float64))))


def finite_features(features: dict[str, np.ndarray]) -> bool:
    return bool(features) and all(np.isfinite(v).all() for v in features.values())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--openpi-src", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--seed", type=int, default=18018)
    args = parser.parse_args()

    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for the pi0.5 gate")
    from vla_diag_layer3.adapters_extra import Pi05TorchProbePolicy
    from vla_diag_layer3.hooks_torch import UnifiedProbeDriver

    checkpoint = Path(args.checkpoint).resolve()
    config_bytes = (checkpoint / "config.json").read_bytes()
    config = json.loads(config_bytes)
    norm_stats = checkpoint / "assets" / "physical-intelligence" / "libero" / "norm_stats.json"
    if not norm_stats.is_file() or not (checkpoint / "model.safetensors").is_file():
        raise FileNotFoundError("pi0.5 checkpoint is missing model.safetensors or norm_stats.json")

    result: dict[str, object] = {
        "schema": "codex-018-pi05-gate-v1",
        "upstream_commit": "215abfb",
        "checkpoint_public_id": "gs://openpi-assets/checkpoints/pi05_libero",
        "checkpoint_config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "config": config,
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", ""),
        "device": str(args.device),
        "torch_version": torch.__version__,
        "gpu_name": torch.cuda.get_device_name(0),
        "seed": int(args.seed),
        "criteria": {
            "determinism_max_abs_diff": 1e-6,
            "expected_native_chunk": [10, 7],
            "expected_replan_horizon": 5,
            "expected_proprio_nc": 0.0,
        },
    }

    policy = None
    try:
        torch.cuda.reset_peak_memory_stats()
        start_load = time.perf_counter()
        policy = Pi05TorchProbePolicy(
            checkpoint_path=checkpoint,
            openpi_src=args.openpi_src,
            device=args.device,
            num_steps=10,
            discrete_state_input=False,
            replan_horizon=5,
        )
        result["load_latency_ms"] = round((time.perf_counter() - start_load) * 1000.0, 3)
        diagnostics = dict(policy.last_diagnostics)
        if "norm_stats_ref" in diagnostics:
            diagnostics["norm_stats_ref"] = "assets/physical-intelligence/libero/norm_stats.json"
        result["adapter_diagnostics"] = diagnostics
        modules = policy.get_probe_modules()
        result["probe_modules"] = sorted(modules)
        expected_modules = {"C1_vision_encoder", "C2_vlm_fusion", "C3_action_head_in"}
        if set(modules) != expected_modules:
            raise RuntimeError(f"unexpected probe modules: {sorted(modules)}")

        base = observation(args.seed)

        def run_chunk(obs: SimpleNamespace, seed: int) -> tuple[np.ndarray, dict[str, np.ndarray], float]:
            policy.reset()
            seed_all(seed)
            start = time.perf_counter()
            with UnifiedProbeDriver(policy, store_dtype="float32", pool="mean") as driver:
                driver._hook_mgr.pop_step()
                chunk = np.asarray(policy.predict_chunk(obs), dtype=np.float32)
                features = driver._hook_mgr.pop_step()
            latency = (time.perf_counter() - start) * 1000.0
            return chunk, features, latency

        # Use a fresh driver for each stateless chunk so all controls share the same hook path.
        base_chunk, base_features, base_latency = run_chunk(base, args.seed)
        repeat_chunk, repeat_features, repeat_latency = run_chunk(base, args.seed)
        zero_chunk, zero_features, zero_latency = run_chunk(clone_with_state(base, True), args.seed)
        ext_chunk, ext_features, ext_latency = run_chunk(clone_with_view(base, "agentview_image"), args.seed)
        wrist_chunk, wrist_features, wrist_latency = run_chunk(clone_with_view(base, "robot0_eye_in_hand_image"), args.seed)

        def feature_diffs(left: dict[str, np.ndarray], right: dict[str, np.ndarray]) -> dict[str, float]:
            return {key: diff_arrays(left[key], right[key]) for key in sorted(set(left) & set(right))}

        result["stateless"] = {
            "base_shape": list(base_chunk.shape),
            "base_finite": bool(np.isfinite(base_chunk).all() and finite_features(base_features)),
            "base_range": [float(np.min(base_chunk)), float(np.max(base_chunk))],
            "latency_ms": [round(base_latency, 3), round(repeat_latency, 3), round(zero_latency, 3), round(ext_latency, 3), round(wrist_latency, 3)],
            "repeat_action_max_abs_diff": diff_arrays(base_chunk, repeat_chunk),
            "repeat_feature_max_abs_diff": feature_diffs(base_features, repeat_features),
            "proprio_zero_action_max_abs_diff": diff_arrays(base_chunk, zero_chunk),
            "proprio_zero_feature_max_abs_diff": feature_diffs(base_features, zero_features),
            "external_zero_action_max_abs_diff": diff_arrays(base_chunk, ext_chunk),
            "external_zero_feature_max_abs_diff": feature_diffs(base_features, ext_features),
            "wrist_zero_action_max_abs_diff": diff_arrays(base_chunk, wrist_chunk),
            "wrist_zero_feature_max_abs_diff": feature_diffs(base_features, wrist_features),
            "base_action_sha256": digest_array(base_chunk),
        }

        policy.reset()
        seed_all(args.seed + 1)
        infer_calls = 0
        original_infer = policy._policy.infer

        def counted_infer(*call_args: object, **call_kwargs: object):
            nonlocal infer_calls
            infer_calls += 1
            return original_infer(*call_args, **call_kwargs)

        policy._policy.infer = counted_infer
        queue_actions = []
        queue_sizes = []
        for _ in range(6):
            queue_actions.append(np.asarray(policy.predict(base), dtype=np.float32).copy())
            queue_sizes.append(len(policy._chunk_queue))
        policy._policy.infer = original_infer
        result["scheduling"] = {
            "inference_calls_for_six_actions": infer_calls,
            "queue_sizes_after_each_action": queue_sizes,
            "action_shapes": [list(x.shape) for x in queue_actions],
            "first_five_finite": bool(np.isfinite(np.stack(queue_actions[:5])).all()),
            "sixth_finite": bool(np.isfinite(queue_actions[5]).all()),
        }
        result["vram"] = {
            "allocated_gb": round(torch.cuda.memory_allocated() / (1024**3), 3),
            "peak_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 3),
            "total_gb": round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 3),
        }

        stateless = result["stateless"]
        scheduling = result["scheduling"]
        nc_ok = (
            stateless["proprio_zero_action_max_abs_diff"] == 0.0
            and all(value == 0.0 for value in stateless["proprio_zero_feature_max_abs_diff"].values())
        )
        visual_ok = (
            stateless["external_zero_action_max_abs_diff"] > 0.0
            or any(value > 0.0 for value in stateless["external_zero_feature_max_abs_diff"].values())
        ) and (
            stateless["wrist_zero_action_max_abs_diff"] > 0.0
            or any(value > 0.0 for value in stateless["wrist_zero_feature_max_abs_diff"].values())
        )
        result["gates"] = {
            "construction": True,
            "shape": stateless["base_shape"] == [10, 7] and stateless["base_finite"],
            "determinism": stateless["repeat_action_max_abs_diff"] <= 1e-6 and all(value <= 1e-6 for value in stateless["repeat_feature_max_abs_diff"].values()),
            "vision_only_nc": nc_ok,
            "visual_streams_consumed": visual_ok,
            "scheduling": scheduling["inference_calls_for_six_actions"] == 2 and scheduling["queue_sizes_after_each_action"] == [4, 3, 2, 1, 0, 4],
            "resource": result["vram"]["peak_gb"] < 30.5,
        }
        result["pass"] = bool(all(result["gates"].values()))
    except Exception as exc:
        result["pass"] = False
        result["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if policy is not None:
            policy.close()
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, out)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())

