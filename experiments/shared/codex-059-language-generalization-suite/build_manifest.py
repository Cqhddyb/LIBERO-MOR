"""Build a deterministic language-generalization manifest from frozen source manifests."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "manifest_language_generalization_v1.json"
CORE = ROOT / "experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json"
ROBOTWIN = ROOT / "experiments/shared/codex-042-robotwin-task-inventory/manifest_robotwin2_task_inventory_v1.json"
SUITES = {
    "libero_spatial": [0, 1, 2],
    "libero_object": [0, 1, 2],
    "libero_goal": [0, 1, 2],
    "libero_10": [0, 1, 2],
}
FAMILIES = [
    ("lexical_paraphrase", "same_scene_paraphrase"),
    ("spatial_relation_counterfactual", "relation_swap"),
    ("referent_ambiguity", "clarification_required"),
    ("compositional_instruction", "clause_reorder"),
    ("unseen_object_name", "object_name_substitution"),
]


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build() -> dict[str, Any]:
    core = load(CORE)
    by_key = {(str(row["suite"]), int(row["task_id"])): row for row in core["tasks"]}
    source_tasks = []
    for suite, ids in SUITES.items():
        for task_id in ids:
            row = by_key.get((suite, task_id))
            if row is None:
                raise ValueError(f"missing source task: {suite}:{task_id}")
            if suite == "libero_object" and task_id in {7, 8, 9}:
                raise ValueError("sealed task selected")
            source_tasks.append({
                "benchmark": "libero",
                "source_task": f"{suite}:task_{task_id:03d}",
                "suite": suite,
                "task_id": task_id,
                "task_name": row["task_name"],
                "language_instruction": row["language_instruction"],
                "bddl_file": row["bddl_file"],
                "init_states_file": row["init_states_file"],
                "source_manifest": str(CORE.relative_to(ROOT)).replace("\\", "/"),
                "adapter_status": "replay_ready_candidate",
            })
    extension = load(ROBOTWIN)["tasks"]
    extension_by_id = {str(item["task_id"]): item for item in extension}
    for item in load(Path(__file__).with_name("contract.json"))["extension_task_refs"]:
        source = extension_by_id.get(item["task_id"])
        if source is None:
            raise ValueError(f"missing RoboTwin task ref: {item['task_id']}")
        source_tasks.append({
            "benchmark": "robotwin2",
            "source_task": item["task_id"],
            "task_name": source["display_name"],
            "probe_family": item["probe_family"],
            "official_slug": source["official_slug"],
            "official_path": source["official_path"],
            "adapter_status": "adapter_required",
        })
    variants = []
    for source in source_tasks:
        for family, transform in FAMILIES:
            source_id = source["source_task"].replace(":", "_")
            variant_id = f"lang1_{source_id}_{family}"
            variants.append({
                "variant_id": variant_id,
                "benchmark": source["benchmark"],
                "source_task": source["source_task"],
                "task_name": source["task_name"],
                "probe_family": family,
                "transform": transform,
                "semantic_contract": {
                    "target_identity": "must_match_source_task_unless_counterfactual_or_unseen_object",
                    "destination_identity": "must_match_source_task_unless_counterfactual",
                    "spatial_relation": "must_match_source_task_unless_counterfactual",
                    "ordered_subgoals": "preserve_source_order_for_non_compositional_variants",
                    "ambiguity": family == "referent_ambiguity",
                },
                "source": {key: value for key, value in source.items() if key not in {"task_name"}},
                "adapter_status": source["adapter_status"],
                "score_status": "not_run",
            })
    contract = load(Path(__file__).with_name("contract.json"))
    manifest = {
        "schema_version": "vla-diag-language-generalization-manifest-v1",
        "protocol": "vla-diag-language-grounding-v1",
        "benchmark": "vla_diag_language_generalization",
        "status": "planned",
        "score_eligible": False,
        "source_manifest_sha256": digest({"core": CORE.read_text(encoding="utf-8"), "robotwin": ROBOTWIN.read_text(encoding="utf-8")}),
        "probe_families": contract["probe_families"],
        "tasks": variants,
        "statistics": {
            "source_tasks": len(source_tasks),
            "variants": len(variants),
            "libero_source_tasks": sum(item["benchmark"] == "libero" for item in source_tasks),
            "robotwin_source_tasks": sum(item["benchmark"] == "robotwin2" for item in source_tasks),
            "by_probe_family": {family: sum(item["probe_family"] == family for item in variants) for family, _ in FAMILIES},
        },
    }
    manifest["manifest_sha256"] = digest(manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    value = build()
    if args.verify:
        existing = load(args.verify)
        if existing.get("manifest_sha256") != value["manifest_sha256"]:
            raise SystemExit("manifest digest mismatch")
        print(json.dumps({"status": "passed", "manifest_sha256": value["manifest_sha256"], "variants": value["statistics"]["variants"]}, indent=2))
        return 0
    args.out.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "written", "out": str(args.out), "manifest_sha256": value["manifest_sha256"], "variants": value["statistics"]["variants"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
