"""Verify the checked-in VLA-Diag v2 Core and OOD manifest pair.

This is a specification gate only.  It validates task/severity pairing and the
sealed-task boundary, but it never creates a simulator, loads a policy, or
counts a rollout.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "experiments" / "shared" / "vla-diag-v2-robustness"
LIBERO_ROOT = ROOT / "libero" / "libero"
SEALED = {7, 8, 9}


def need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def load_generator():
    source = ROOT / "libero" / "libero" / "benchmark" / "multimodal_manifest.py"
    spec = importlib.util.spec_from_file_location("vla_diag_v2_manifest_gate", source)
    if spec is None or spec.loader is None:
        raise ImportError(source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


generator = load_generator()


def read_manifest(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    value = json.loads(raw)
    need(isinstance(value, dict), f"manifest is not an object: {path}")
    return value, hashlib.sha256(raw).hexdigest()


def verify_one(path: Path, *, expected_name: str, expected_ood: bool) -> dict[str, Any]:
    manifest, sha = read_manifest(path)
    generator.validate_manifest(manifest, libero_root=LIBERO_ROOT)
    need(manifest["schema_version"] == "vla-diag-manifest-v2", "schema drift")
    benchmark = manifest["benchmark"]
    need(benchmark["protocol_version"] == "vla-diag-v2", "protocol drift")
    need(benchmark["name"] == expected_name, "benchmark name drift")
    need(benchmark["contains_rollouts"] is False, "manifest contains rollout payload")
    need(manifest["clean_baseline"]["included"] is False, "clean baseline mixed into manifest")
    sampling = manifest["sampling"]
    need(sampling["exclude_task_ids"]["libero_object"] == [7, 8, 9],
         "sealed task exclusion drift")
    object_ids = {
        int(task["task_id"])
        for task in manifest["tasks"]
        if task["suite"] == "libero_object"
    }
    need(object_ids and object_ids.isdisjoint(SEALED), "sealed task present")
    need(len(manifest["tasks"]) == 37, "v2 task count drift")
    entries = manifest["entries"]
    s0 = [row for row in entries if row.get("s0_identity") is True]
    need(s0, "missing s0 identity controls")
    need(all(row["severity_label"] == "s0" and row["severity"] == 0 for row in s0),
         "s0 row identity drift")
    if expected_ood:
        need(all(bool(row.get("held_out_ood", False)) for row in s0),
             "OOD s0 flag drift")
    else:
        need(all(not row.get("held_out_ood", False) for row in s0),
             "core s0 marked as held-out OOD")
    is_ood = all(bool(row.get("held_out_ood")) for row in entries)
    need(is_ood is expected_ood, "OOD flag drift")
    return {
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "sha256": sha,
        "tasks": manifest["statistics"]["total_tasks"],
        "variants": manifest["statistics"]["total_variants"],
        "s0_variants": len(s0),
        "sealed_task_ids_present": sorted(object_ids & SEALED),
        "by_suite": manifest["statistics"]["by_suite"],
        "by_modality": manifest["statistics"]["by_modality"],
        "by_perturbation": manifest["statistics"]["by_perturbation"],
        "status": "verified",
    }


def build_receipt(directory: Path = DEFAULT_DIR) -> dict[str, Any]:
    core = verify_one(
        directory / "manifest_v2_core.json",
        expected_name="vla_diag_v2_core",
        expected_ood=False,
    )
    ood = verify_one(
        directory / "manifest_v2_ood_l3c.json",
        expected_name="vla_diag_v2_ood_l3c",
        expected_ood=True,
    )
    receipt = {
        "schema": "vla-diag-v2-manifest-gate-v1",
        "status": "passed",
        "physical_trials": 0,
        "model_scores": 0,
        "sealed_libero_object_tasks_touched": False,
        "core": core,
        "ood_l3c": ood,
        "score_boundary": "specification_only; no rollout or model result",
    }
    validate_receipt(receipt)
    return receipt


def validate_receipt(receipt: dict[str, Any]) -> None:
    need(receipt.get("schema") == "vla-diag-v2-manifest-gate-v1", "receipt schema drift")
    need(receipt.get("status") == "passed" and
         receipt.get("physical_trials") == 0 and
         receipt.get("model_scores") == 0 and
         receipt.get("sealed_libero_object_tasks_touched") is False,
         "manifest score boundary drift")
    for key in ("core", "ood_l3c"):
        row = receipt.get(key, {})
        need(row.get("status") == "verified" and
             row.get("sealed_task_ids_present") == [],
             f"{key} verification drift")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        raw = args.verify.read_bytes().replace(b"\r\n", b"\n")
        receipt = json.loads(raw)
        validate_receipt(receipt)
        need(json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True).encode() + b"\n" == raw,
             "receipt bytes changed")
    else:
        receipt = build_receipt(args.directory)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(
                json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
                encoding="utf-8",
            )
    print(json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True))


if __name__ == "__main__":
    main()
