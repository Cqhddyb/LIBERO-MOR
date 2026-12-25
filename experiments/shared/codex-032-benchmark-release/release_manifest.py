"""AT10: build and verify the public VLA-Diag release manifest.

This is an audit index over already completed artifacts. It does not rerun a
policy, create new physical trials, or turn pending model contracts into
completed evaluations.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ATLAS = ROOT / "experiments/shared/codex-031-atlas"
CORE = ROOT / "experiments/shared/vla-diag-four-suite-core-probes"
PACE = ROOT / "experiments/shared/vla-diag-multimodel-and-pace"
EXPANSION = ROOT / "experiments/shared/codex-024-b3"
TEN = EXPANSION / "ten_policy"
CONTRACTS = ROOT / "artifacts/model_io_contracts.json"
DUAL = ATLAS / "dual_census.json"
CENSUS = ATLAS / "census.json"

MODEL_ORDER = (
    "openvla_oft", "pi05", "univla", "groot_n1", "cogact", "pi0_fast",
    "smolvla", "intact_zero", "tbdvla", "molmoact2_libero",
)
PENDING_MODELS = ("avavla", "rovla")
CARD_FILES = {model: f"diagnostic_card_{model}.json" for model in MODEL_ORDER}
GATE_FILES = {model: f"gate03_{model}.json" for model in MODEL_ORDER}
BASE_MODELS = MODEL_ORDER[:8]
BASE_AUDIT = PACE / "multimodel_audit_manifest.json"


def _ensure_import_paths():
    """Expose the audited helper modules without depending on cwd."""
    for path in (EXPANSION, CORE, PACE):
        value = str(path)
        if value not in sys.path:
            sys.path.insert(0, value)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def canonical_bytes(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def sha(path):
    return hashlib.sha256(canonical_bytes(path)).hexdigest()


def relative(path):
    return path.relative_to(ROOT).as_posix()


def artifact(path):
    need(path.is_file(), f"missing artifact: {relative(path)}")
    return {"path": relative(path), "sha256": sha(path), "bytes": len(canonical_bytes(path))}


def card_path(model):
    return PACE / CARD_FILES[model] if model in BASE_MODELS else TEN / CARD_FILES[model]


def gate_path(model):
    return BASE_AUDIT if model in BASE_MODELS else TEN / GATE_FILES[model]


def canonical_card(path, model):
    _ensure_import_paths()
    card = read(path)
    need(card.get("model_id") == model, f"{model}: card identity")
    recorded = card.get("card_sha256")
    body = dict(card)
    body.pop("card_sha256", None)
    from diagnostic_card import canonical_json_sha256
    need(recorded == canonical_json_sha256(body), f"{model}: card digest")
    provenance = card.get("provenance", {})
    need(provenance.get("gate03_passed") is True, f"{model}: gate provenance")
    need(provenance.get("cpu_subprocess_replays_passed") ==
         provenance.get("cpu_subprocess_replays_total"), f"{model}: CPU replay")
    return card


def verify_source_audits():
    _ensure_import_paths()
    import audit_expansion

    result = audit_expansion.verify(TEN)
    need((result["core_n"], result["pace_n"]) == (5255, 1560),
         "ten-policy audited counts")
    return result


def verify_cards_and_tables():
    archive = read(BASE_AUDIT)
    need(archive.get("models_completed") == list(BASE_MODELS), "eight-model archive order")
    provenance = archive.get("per_model_provenance", {})
    cards = {}
    for model in MODEL_ORDER:
        path = card_path(model)
        cards[model] = canonical_card(path, model)
        if model in BASE_MODELS:
            row = provenance.get(model, {})
            need(row.get("card_file") == CARD_FILES[model] and
                 row.get("gate03_passed") is True and
                 row.get("card_sha256") == cards[model].get("card_sha256"),
                 f"{model}: archive provenance")
        else:
            gate = read(gate_path(model))
            need(gate.get("model_id") == model and gate.get("gate_passed") is True,
                 f"{model}: gate")
    with (TEN / "table1_multidim_capabilities.csv").open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    need([row["model_id"] for row in rows] == list(MODEL_ORDER), "table1 model order")
    need(len(rows) == 10, "table1 model count")
    return cards


def verify_atlas_bank():
    census = read(CENSUS)
    summary = census["summary"]
    need(summary["groups"] == 900 and summary["new_environments"] == 1760,
         "Atlas scene bank count")
    need(summary["distinct_semantics"] == 180 and summary["policy_runs"] == 0,
         "Atlas semantic bank boundary")
    dual = read(DUAL)["summary"]
    total = dual["total"]
    need(dual["semantic_denominator"] == 180, "Atlas semantic denominator")
    need(total["n"] == 360 and total["both_carried"] == 360 and
         total["strict"] == 348 and total["strict20"] == 345,
         "Atlas dual witness counts")
    need(dual["graphs_with_witness"] == 180 and dual["graphs_both"] == 168,
         "Atlas graph witness counts")
    return {
        "workspaces": 4,
        "scene_graphs": 180,
        "semantic_denominator": 180,
        "scene_task_groups": summary["groups"],
        "accepted_initial_physics": summary["accepted"],
        "dual_transfer_trials": total["n"],
        "dual_both_carried": total["both_carried"],
        "dual_strict": total["strict"],
        "dual_strict20": total["strict20"],
        "graphs_with_witness": dual["graphs_with_witness"],
        "graphs_with_both_assignments": dual["graphs_both"],
        "learned_policy_calls": 0,
        "interpretation": "physical feasibility and verifier coverage only",
    }


def build():
    cards = verify_cards_and_tables()
    audited = verify_source_audits()
    atlas_bank = verify_atlas_bank()
    contracts = read(CONTRACTS)
    contract_order = contracts.get("model_order")
    need(contract_order == [*MODEL_ORDER[:8], "avavla", "tbdvla", "molmoact2_libero", "rovla"]
         or set(contract_order) == set((*MODEL_ORDER, *PENDING_MODELS)),
         "model contract order")
    core_manifest = read(CORE / "manifest_vla_diag_core_v1.json")
    multimodel = read(PACE / "multimodel_audit_manifest.json")
    need(multimodel.get("models_completed") == list(MODEL_ORDER[:8]),
         "eight-model archive identity")
    need(multimodel.get("sealed_holdout_touched") is False and
         multimodel.get("rua_claims_made") is False, "archive evidence boundary")

    model_rows = []
    for model in MODEL_ORDER:
        card = cards[model]
        model_rows.append({
            "model_id": model,
            "display_name": card["display_name"],
            "status": "completed",
            "card": artifact(card_path(model)),
            "gate": artifact(gate_path(model)),
            "n_evaluated_episodes": card["provenance"]["n_evaluated_episodes"],
            "cpu_replays": card["provenance"]["cpu_subprocess_replays_passed"],
        })
    pending = [{"model_id": model, "status": "pending",
                "reason": "contract exists but no completed release artifact"}
               for model in PENDING_MODELS]
    source_files = [
        artifact(CORE / "manifest_vla_diag_core_v1.json"),
        artifact(PACE / "multimodel_audit_manifest.json"),
        artifact(TEN / "audit.json"),
        artifact(TEN / "table1_multidim_capabilities.csv"),
        artifact(TEN / "table2_stage7_pace_closed_loop.md"),
        artifact(ATLAS / "census.json"),
        artifact(ATLAS / "dual_census.json"),
        artifact(CONTRACTS),
    ]
    return {
        "schema_version": "vla-diag-release-manifest-v1",
        "status": "audited",
        "completed_models": model_rows,
        "pending_models": pending,
        "model_contract_count": len(contract_order),
        "four_suite_core": {
            "suites": ["libero_spatial", "libero_object", "libero_goal", "libero_10"],
            "core_manifest_sha256": sha(CORE / "manifest_vla_diag_core_v1.json"),
            "eight_model_archive_sha256": sha(PACE / "multimodel_audit_manifest.json"),
            "ten_policy_audit_sha256": sha(TEN / "audit.json"),
            "audited_core_rows": audited["core_n"],
            "audited_pace_rows": audited["pace_n"],
        },
        "expanded_physical_bank": atlas_bank,
        "evidence_boundary": {
            "sealed_holdout_touched": False,
            "rua_claims_made": False,
            "new_model_calls": 0,
            "new_physical_trials": 0,
            "learned_policy_scores_from_atlas_positive_control": False,
        },
        "source_artifacts": source_files,
    }


def verify(manifest):
    need(isinstance(manifest, dict) and manifest.get("schema_version") ==
         "vla-diag-release-manifest-v1", "release schema")
    need(manifest.get("status") == "audited", "release status")
    completed = manifest.get("completed_models")
    pending = manifest.get("pending_models")
    need([row["model_id"] for row in completed] == list(MODEL_ORDER),
         "completed model list")
    need([row["model_id"] for row in pending] == list(PENDING_MODELS),
         "pending model list")
    rebuilt = build()
    need(rebuilt == manifest, "release manifest drift")
    return True


def card(manifest):
    bank = manifest["expanded_physical_bank"]
    return "\n".join([
        "# VLA-Diag Release Manifest v1",
        "",
        "This release index audits existing artifacts; it does not add model calls or physical trials.",
        "",
        f"- Completed models: **{len(manifest['completed_models'])}**",
        f"- Pending model contracts: **{len(manifest['pending_models'])}**",
        f"- Four-suite audited core rows: **{manifest['four_suite_core']['audited_core_rows']}**",
        f"- Pace rows: **{manifest['four_suite_core']['audited_pace_rows']}**",
        f"- Atlas semantic scene graphs: **{bank['scene_graphs']}**",
        f"- Atlas dual-transfer positive-control trials: **{bank['dual_transfer_trials']}**",
        f"- Atlas strict / strict20: **{bank['dual_strict']} / {bank['dual_strict20']}**",
        "",
        "The Atlas bank is physical-feasibility and verifier-coverage evidence, not learned-policy performance.",
        "Avavla and RoVLA remain pending and are excluded from the completed table.",
        "RUA is excluded from this native VLA release index.",
        "",
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    if args.verify:
        manifest = read(args.verify)
        verify(manifest)
        print(sha(args.verify))
        return
    manifest = build()
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "release_manifest.json"
    path.write_bytes(json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False).encode() + b"\n")
    (out / "release_card.md").write_text(card(manifest), encoding="utf-8")
    print(json.dumps({"status": "passed", "completed_models": len(manifest["completed_models"]),
                      "pending_models": len(manifest["pending_models"]),
                      "scene_graphs": manifest["expanded_physical_bank"]["scene_graphs"],
                      "dual_trials": manifest["expanded_physical_bank"]["dual_transfer_trials"]},
                     sort_keys=True))


if __name__ == "__main__":
    main()
