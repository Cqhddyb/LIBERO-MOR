"""Portable child-process factories for models with incompatible dependencies.

Use explicit kwargs or the environment variables documented in docs/models.md.
Checkpoints and upstream repositories are supplied by the caller.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys

from .rpc import IsolatedPolicy

ROOT = Path(__file__).resolve().parents[1]


def _source(value, variable, default):
    return Path(value or os.getenv(variable) or ROOT / "third_party" / default).expanduser()


def _runtime(*paths, **variables):
    search = [str(path) for path in paths if path]
    if os.getenv("PYTHONPATH"):
        search.append(os.environ["PYTHONPATH"])
    return {
        "PYTHONPATH": os.pathsep.join(search),
        "TOKENIZERS_PARALLELISM": "false",
        "HF_HUB_OFFLINE": os.getenv("HF_HUB_OFFLINE", "1"),
        "TRANSFORMERS_OFFLINE": os.getenv("TRANSFORMERS_OFFLINE", "1"),
        **variables,
    }


def ava_policy(checkpoint_path, *, suite, device="cuda:0", python=None,
               repo_path=None, transformers_path=None):
    source = _source(repo_path, "AVA_VLA_ROOT", "AVA-VLA")
    transformers = transformers_path or os.getenv("AVA_VLA_TRANSFORMERS_ROOT")
    paths = [ROOT, source]
    if transformers:
        paths.append(Path(transformers).expanduser() / "src")
    return IsolatedPolicy(
        checkpoint_path, python=python or os.getenv("AVA_VLA_PYTHON") or sys.executable,
        target="benchmark_plugins.avavla:AVAPolicy", runtime_env=_runtime(*paths),
        adapter_kwargs={"suite": suite, "device": device},
    )


def tbd_policy(checkpoint_path, *, device="cuda:0", python=None,
               repo_path=None, backbone_assets=None):
    source = _source(repo_path, "TBD_LEROBOT_ROOT", "tbd-lerobot")
    backbone = _source(backbone_assets, "TBD_BACKBONE_ASSETS", "tbd-qwen3-assets")
    return IsolatedPolicy(
        checkpoint_path, python=python or os.getenv("TBD_VLA_PYTHON") or sys.executable,
        target="benchmark_plugins.tbdvla:TBDPolicy",
        runtime_env=_runtime(ROOT, source / "src"),
        adapter_kwargs={"backbone_assets": str(backbone), "device": device},
    )


def _octo_policy(checkpoint_path, *, statistics_key, action_space, step=None,
                 python=None, repo_path=None, statistics_path=None):
    source = _source(repo_path, "OCTO_ROOT", "octo")
    return IsolatedPolicy(
        checkpoint_path, python=python or os.getenv("OCTO_PYTHON") or sys.executable,
        target="benchmark_plugins.octo:OctoPolicy",
        runtime_env=_runtime(ROOT, source, XLA_PYTHON_CLIENT_PREALLOCATE="false"),
        adapter_kwargs={
            "statistics_path": str(statistics_path or Path(checkpoint_path) / "dataset_statistics.json"),
            "statistics_key": statistics_key, "action_space": action_space, "step": step,
        },
    )


def octo_base_policy(checkpoint_path, *, device="cuda:0", suite=None,
                     statistics_key="fractal20220817_data", **kwargs):
    del device, suite
    return _octo_policy(checkpoint_path, statistics_key=statistics_key,
                        action_space="oxe_metres_euler", **kwargs)


def octo_libero_policy(checkpoint_path, *, suite, device="cuda:0", step=30000,
                       statistics_key=None, **kwargs):
    del device
    key = statistics_key or ("libero_10_original_no_noops" if suite == "libero_10" else "libero_90_original")
    return _octo_policy(checkpoint_path, statistics_key=key, step=step,
                        action_space="libero", **kwargs)


__all__ = ["ava_policy", "tbd_policy", "octo_base_policy", "octo_libero_policy"]
