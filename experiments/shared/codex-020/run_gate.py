#!/usr/bin/env python3
"""Run the simulator-only Codex 020 environment gate."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.metadata as metadata
import json
import os
import platform
import sys
from pathlib import Path

import numpy as np


REQUIRED = {
    "numpy": "1.24.3",
    "mujoco": "3.4.0",
    "robosuite": "1.4.1",
    "robomimic": "0.2.0",
    "bddl": "1.0.1",
    "easydict": "1.9",
    "opencv-python": "4.6.0.66",
    "scipy": "1.13.1",
    "scikit-image": "0.25.2",
    "matplotlib": "3.10.9",
    "cloudpickle": None,
    "gym": "0.25.2",
    "PyOpenGL": "4.0.0",
    "glfw": "2.11.1",
    "future": "1.0.0",
    "termcolor": "3.3.0",
}
MODULES = (
    "numpy", "mujoco", "robosuite", "robomimic", "bddl", "easydict",
    "cv2", "scipy", "skimage", "matplotlib", "cloudpickle", "gym",
    "OpenGL", "glfw", "future", "termcolor", "libero",
)
TASK_ASSET_SHA256 = {
    "scenes/libero_floor_base_style.xml": "df092a7d8ac7a5c4d1ce48e9a6dacf2f7ebaa362580e20de46d9644f3d5d1039",
    "stable_hope_objects/alphabet_soup/alphabet_soup.xml": "09a230f3cc5cbb437190adb9d2212ad20edfb5904bda8094a5db7acb2595afc3",
    "stable_hope_objects/salad_dressing/salad_dressing.xml": "dfc46d9f59fce1f814a80d1bd476d93216e8b16489e1761e8f5506e5f30980c8",
    "stable_hope_objects/cream_cheese/cream_cheese.xml": "a1bbeb0321d9d20d723aca62baa54f6012bf74c0af5d4f767a58ca0cdde50d95",
    "stable_hope_objects/milk/milk.xml": "41febcc4121fae47a42f2e667a6b18f722b3feb863241b4533613672c36ad160",
    "stable_hope_objects/tomato_sauce/tomato_sauce.xml": "b13d88bc065d04481150832581812bd0cbc9e4c0efcabccda2dc8d58654ee32b",
    "stable_hope_objects/butter/butter.xml": "2d0d3ffd627243007e8bd8106140f9b5abbf6115a30a59c21405e8c26ffb8aa9",
    "stable_scanned_objects/basket/basket.xml": "9c1a8263944d17f5265de9cb5aec3cee934979dee19361d21f15e2128f22d253",
}


def digest(value: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def package_versions() -> tuple[dict, bool]:
    versions = {}
    ok = True
    for name, expected in REQUIRED.items():
        try:
            actual = metadata.version(name)
            versions[name] = actual
            if expected is not None and actual != expected:
                ok = False
        except Exception as exc:
            versions[name] = {"error": type(exc).__name__, "message": str(exc)}
            ok = False
    return versions, ok


def module_imports() -> tuple[dict, bool]:
    imports = {}
    ok = True
    for name in MODULES:
        try:
            module = importlib.import_module(name)
            imports[name] = {"ok": True, "file": getattr(module, "__file__", None)}
        except Exception as exc:
            imports[name] = {"ok": False, "error": type(exc).__name__, "message": str(exc)}
            ok = False
    return imports, ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--gpu-id", type=int, default=0)
    args = parser.parse_args()

    project = args.project.resolve()
    result = {
        "gate": "codex-020",
        "host": platform.node(),
        "python": {"executable": sys.executable, "version": sys.version},
        "gpu_visible": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "mujoco_gl": os.environ.get("MUJOCO_GL"),
        "pyopengl_platform": os.environ.get("PYOPENGL_PLATFORM"),
        "checks": {},
        "gate_passed": False,
    }

    result["versions"], result["checks"]["versions"] = package_versions()
    result["imports"], result["checks"]["imports"] = module_imports()
    reference = project / "experiments/shared/codex-004/phase4-reference.npz"
    result["reference"] = {
        "path": str(reference),
        "exists": reference.is_file(),
        "bytes": reference.stat().st_size if reference.is_file() else None,
        "sha256": digest(np.frombuffer(reference.read_bytes(), dtype=np.uint8)) if reference.is_file() else None,
    }

    try:
        from OpenGL import GL
        from libero.libero import get_libero_path
        from libero.libero.benchmark import get_benchmark_dict
        from libero.libero.envs import OffScreenRenderEnv

        assets_root = Path(get_libero_path("assets"))
        benchmark = get_benchmark_dict()["libero_object"](task_order_index=0)
        task = benchmark.get_task(0)
        bddl_path = Path(benchmark.get_task_bddl_file_path(0))
        init_path = Path(benchmark.get_task_init_states_file_path(0))
        init_states = np.asarray(benchmark.get_task_init_states(0), dtype=np.float64)
        asset_files = {}
        for relative, expected in TASK_ASSET_SHA256.items():
            path = assets_root / relative
            actual = digest(np.frombuffer(path.read_bytes(), dtype=np.uint8)) if path.is_file() else None
            asset_files[relative] = {
                "exists": path.is_file(),
                "sha256": actual,
                "expected_sha256": expected,
                "matches": actual == expected,
            }
        result["libero"] = {
            "paths": {"bddl": str(bddl_path), "init_states": str(init_path), "assets": str(assets_root)},
            "task": task._asdict(),
            "init_shape": list(init_states.shape),
            "task_asset_files": asset_files,
        }
        result["checks"]["libero_paths_and_assets"] = bool(
            bddl_path.is_file() and init_path.is_file() and all(item["matches"] for item in asset_files.values())
        )

        env = OffScreenRenderEnv(
            bddl_file_name=str(bddl_path),
            use_camera_obs=True,
            has_renderer=False,
            has_offscreen_renderer=True,
            hard_reset=False,
            control_freq=20,
            camera_names=["agentview", "robot0_eye_in_hand"],
            camera_heights=256,
            camera_widths=256,
            camera_depths=False,
            benchmark_distractor_pool=0,
            image_degradation="none",
            render_gpu_device_id=args.gpu_id,
        )
        try:
            seed = 60100
            env.seed(seed)
            env.reset()
            obs1 = env.set_init_state(init_states[0])
            state1 = np.asarray(env.get_sim_state(), dtype=np.float64).copy()
            image_keys = ("agentview_image", "robot0_eye_in_hand_image")
            images1 = {
                key: {
                    "shape": list(np.asarray(obs1[key]).shape),
                    "dtype": str(np.asarray(obs1[key]).dtype),
                    "sha256": digest(obs1[key]),
                }
                for key in image_keys
            }
            renderer = GL.glGetString(GL.GL_RENDERER)
            renderer = renderer.decode() if renderer else None
            zero_action = np.array([0., 0., 0., 0., 0., 0., -1.], dtype=np.float32)
            stepped_obs, _, done, _ = env.step(zero_action)
            step_state = np.asarray(env.get_sim_state(), dtype=np.float64).copy()
            step_ok = bool(
                np.isfinite(step_state).all()
                and all(np.isfinite(np.asarray(stepped_obs[key])).all() for key in image_keys)
                and not bool(done)
            )
            env.seed(seed)
            env.reset()
            obs2 = env.set_init_state(init_states[0])
            state2 = np.asarray(env.get_sim_state(), dtype=np.float64).copy()
            images2 = {
                key: {
                    "shape": list(np.asarray(obs2[key]).shape),
                    "dtype": str(np.asarray(obs2[key]).dtype),
                    "sha256": digest(obs2[key]),
                }
                for key in image_keys
            }
            state_equal = bool(np.array_equal(state1, state2))
            image_equal = all(images1[key]["sha256"] == images2[key]["sha256"] for key in image_keys)
            result["sim"] = {
                "renderer": renderer,
                "state_length": int(state1.size),
                "state_sha256": digest(state1),
                "state2_sha256": digest(state2),
                "images1": images1,
                "images2": images2,
                "state_equal": state_equal,
                "image_equal": image_equal,
                "zero_action": zero_action.tolist(),
                "step_state_finite": bool(np.isfinite(step_state).all()),
                "step_done": bool(done),
                "step_ok": step_ok,
            }
            result["checks"]["renderer"] = bool(renderer)
            result["checks"]["deterministic_reset_state"] = state_equal
            result["checks"]["deterministic_reset_images"] = image_equal
            result["checks"]["zero_action_step"] = step_ok
        finally:
            env.close()
    except Exception as exc:
        result["checks"]["libero_simulation"] = False
        result["simulation_error"] = {"type": type(exc).__name__, "message": str(exc)}

    result["gate_passed"] = bool(result["checks"]) and all(result["checks"].values()) and result["reference"]["exists"]
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result["gate_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
