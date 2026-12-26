"""Build a replay-ready Pi0.5 lexical-paraphrase extension manifest.

This is an extension manifest derived from the frozen VLA-Diag v2 manifest.  It
selects the first three source tasks from each of the four LIBERO suites and one
paired ``paraphrase/easy/seed_index=0`` cell per task.  The underlying physics,
init state, severity protocol and source task hashes remain those of v2; only
the language operator is retained for this bounded extension run.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
CORE = ROOT / "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json"
OUT = Path(__file__).resolve().parent / "manifest_pi05_language_paraphrase_v1.json"
TASK_KEYS = tuple(
    (suite, task_id)
    for suite in ("libero_spatial", "libero_object", "libero_goal", "libero_10")
    for task_id in (0, 1, 2)
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _manifest_module():
    path = ROOT / "libero/libero/benchmark/multimodal_manifest.py"
    spec = importlib.util.spec_from_file_location("codex068_manifest_api", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def build() -> dict[str, Any]:
    core = _load(CORE)
    task_by_key = {(str(row["suite"]), int(row["task_id"])): row for row in core["tasks"]}
    missing_tasks = [key for key in TASK_KEYS if key not in task_by_key]
    if missing_tasks:
        raise ValueError(f"missing source tasks: {missing_tasks}")
    tasks = [copy.deepcopy(task_by_key[key]) for key in TASK_KEYS]

    selected = [
        copy.deepcopy(row)
        for row in core["entries"]
        if (str(row["suite"]), int(row["task_id"])) in TASK_KEYS
        and str(row.get("kind")) == "paraphrase"
        and str(row.get("severity_label")) == "easy"
        and int(row.get("seed_index", -1)) == 0
    ]
    expected = len(TASK_KEYS)
    if len(selected) != expected:
        raise ValueError(f"expected {expected} paraphrase entries, found {len(selected)}")
    selected.sort(key=lambda row: (str(row["suite"]), int(row["task_id"])))
    for episode, row in enumerate(selected):
        row["episode"] = episode

    manifest = {
        "schema_version": core["schema_version"],
        "benchmark": copy.deepcopy(core["benchmark"]),
        "sampling": {
            "name": "vla_diag_language_paraphrase_v1",
            "seed": int(core["sampling"]["seed"]),
            "suites": ["libero_spatial", "libero_object", "libero_goal", "libero_10"],
            "perturbations": ["paraphrase"],
            "severities": ["easy"],
            "num_seeds": 1,
            "init_states_per_task": int(core["sampling"]["init_states_per_task"]),
        },
        "clean_baseline": {
            "paired_by_evaluator": True,
            "source_manifest": str(CORE.relative_to(ROOT)).replace("\\", "/"),
            "condition": "clean",
        },
        "tasks": tasks,
        "entries": selected,
    }
    manifest["benchmark"]["name"] = "vla_diag_language_paraphrase_v1"
    manifest["benchmark"]["extension_of"] = "vla_diag_v2_core"
    manifest["benchmark"]["contains_rollouts"] = False
    api = _manifest_module()
    manifest["statistics"] = api.summarize_manifest(manifest)
    api.validate_manifest(manifest, libero_root=ROOT / "libero/libero")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    value = build()
    if args.verify:
        existing = _load(args.verify)
        if existing != value:
            raise SystemExit("language paraphrase manifest mismatch")
        print(json.dumps({"status": "passed", "entries": len(value["entries"])}, indent=2))
        return 0
    args.out.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "written", "out": str(args.out), "entries": len(value["entries"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
