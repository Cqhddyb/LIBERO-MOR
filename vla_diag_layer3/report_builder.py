"""Frozen JSON schema builders, validators, and 4D Diagnostic Card exporters for Layer 3.

Produces verified artifacts conforming strictly to ``LAYER3_ATTRIBUTION_SPEC.md`` Sec. 7
and ``FRAMEWORK_V2_SPEC.md`` Sec. 7.1:
- ``artifacts/layer3a_controls.json`` (schema ``vla-diag-layer3a-v2.0``)
- ``artifacts/layer3_attribution_report.json`` (schema ``vla-diag-layer3-v2.0``)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .stats import classify_root_cause


SCHEMA_LAYER3A = "vla-diag-layer3a-v2.0"
SCHEMA_LAYER3_REPORT = "vla-diag-layer3-v2.0"

REQUIRED_3A_RECORD_KEYS = (
    "model",
    "operator",
    "severity",
    "control_id",
    "variant",
    "n_tasks",
    "n_seeds",
    "sr_clean",
    "sr_pert_base",
    "sr_3a_fixed",
    "r_eng",
    "r_eng_ci95",
    "mcnemar_p",
    "verdict_3a",
    "pass_to_3b",
)


def _sanitize_json(obj: Any) -> Any:
    """Convert NumPy scalars/arrays and NaN/Inf cleanly for strict RFC-8259 JSON."""
    if isinstance(obj, Mapping):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if hasattr(obj, "tolist") and callable(obj.tolist):
        return _sanitize_json(obj.tolist())
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if hasattr(obj, "item") and callable(obj.item):
        return _sanitize_json(obj.item())
    return obj


def build_layer3a_report(
    records: Sequence[Mapping[str, Any]],
    *,
    manifest_v2_sha256: str,
    gate01_verified: bool,
) -> dict[str, Any]:
    """Validate and package Stage 3A zero-training control records."""
    validated: list[dict[str, Any]] = []
    for i, rec in enumerate(records):
        missing = [k for k in REQUIRED_3A_RECORD_KEYS if k not in rec]
        if missing:
            raise ValueError(f"Stage 3A record[{i}] missing required keys: {missing}")
        validated.append(_sanitize_json(dict(rec)))

    return {
        "schema_version": SCHEMA_LAYER3A,
        "manifest_v2_sha256": str(manifest_v2_sha256),
        "gate01_verified": bool(gate01_verified),
        "n_records": len(validated),
        "records": validated,
    }


def build_attribution_entry(
    *,
    model: str,
    paradigm: str,
    operator: str,
    layer2_class: str = "Class I",
    stage3a: Mapping[str, Any] | None = None,
    stage3b: Mapping[str, Any] | None = None,
    stage3c: Mapping[str, Any] | None = None,
    stage3d_whitebox: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one validated attribution entry + 4D Diagnostic Card summary fields."""
    r_eng = stage3a.get("r_eng") if stage3a else None
    r_id = stage3b.get("r_id") if stage3b else None
    delta_clean = stage3b.get("delta_clean_pp") if stage3b else None
    delta_cross = stage3b.get("delta_cross_pp") if stage3b else None
    r_ood = stage3c.get("r_ood_macro") if stage3c else None
    sr_clean = stage3a.get("sr_clean") if stage3a else None
    sr_pert_base = stage3a.get("sr_pert_base") if stage3a else None
    non_consuming = bool(
        stage3a and (stage3a.get("non_consuming") or stage3a.get("verdict_3a") == "NC")
    )

    verdict = classify_root_cause(
        r_eng=r_eng,
        r_id=r_id,
        r_ood=r_ood,
        delta_clean_pp=delta_clean,
        delta_cross_pp=delta_cross,
        sr_clean=sr_clean,
        sr_pert_base=sr_pert_base,
        non_consuming=non_consuming,
    )

    if verdict.tag == "NC":
        repair_str = "NC (Gate 0.3)"
    elif verdict.tag == "Not-Affected":
        repair_str = "not affected (<10pp)"
    elif r_id is not None and r_ood is not None:
        repair_str = f"{r_id:.2f} -> {r_ood:.2f}"
    elif r_id is not None:
        repair_str = f"{r_id:.2f} -> pending"
    elif r_eng is not None and verdict.tag == "Type A":
        repair_str = f"3A R_eng={r_eng:.2f}"
    else:
        repair_str = "pending"

    return _sanitize_json(
        {
            "model": str(model),
            "paradigm": str(paradigm),
            "operator": str(operator),
            "layer2_class": str(layer2_class),
            "stage3a": dict(stage3a) if stage3a is not None else None,
            "stage3b": dict(stage3b) if stage3b is not None else None,
            "stage3c": dict(stage3c) if stage3c is not None else None,
            "stage3d_whitebox": dict(stage3d_whitebox) if stage3d_whitebox is not None else None,
            "final_attribution_tag": verdict.tag,
            "attribution_rationale": verdict.rationale,
            "needs_stage3d": verdict.needs_stage3d,
            "card_summary_fields": {
                "l3_repair_str": repair_str,
                "dominant_root_cause": verdict.dominant_root_cause,
            },
        }
    )


def build_layer3_attribution_report(
    attributions: Sequence[Mapping[str, Any]],
    *,
    manifest_v2_sha256: str,
    model_io_contracts_ref: str = "artifacts/model_io_contracts.json",
) -> dict[str, Any]:
    """Assemble ``artifacts/layer3_attribution_report.json`` (schema v2.0)."""
    tag_counts: dict[str, int] = {}
    items = [_sanitize_json(dict(a)) for a in attributions]
    for a in items:
        t = str(a.get("final_attribution_tag", "Unknown"))
        tag_counts[t] = tag_counts.get(t, 0) + 1
    return {
        "schema_version": SCHEMA_LAYER3_REPORT,
        "manifest_v2_sha256": str(manifest_v2_sha256),
        "model_io_contracts_ref": str(model_io_contracts_ref),
        "summary_tag_counts": tag_counts,
        "attributions": items,
    }


def write_json_artifact(payload: Mapping[str, Any], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(_sanitize_json(payload), indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return out


def format_stage3a_markdown_table(report: Mapping[str, Any]) -> str:
    """Render a paper-ready Markdown summary table for Table 3 (Stage 3A Controls)."""
    lines = [
        "| Model | Operator | Control | Variant | Clean SR | Base Pert SR | 3A Fixed SR | R_eng (95% CI) | McNemar p | Verdict |",
        "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in report.get("records", []):
        r_eng = r.get("r_eng")
        ci = r.get("r_eng_ci95") or [None, None]
        if r_eng is not None and ci[0] is not None and ci[1] is not None:
            reng_s = f"{r_eng:.2f} [{ci[0]:.2f}, {ci[1]:.2f}]"
        elif r_eng is not None:
            reng_s = f"{r_eng:.2f}"
        else:
            reng_s = "N/A"
        mp = r.get("mcnemar_p")
        mp_s = f"{mp:.2e}" if isinstance(mp, (int, float)) else "N/A"
        lines.append(
            f"| {r['model']} | {r['operator']} ({r['severity']}) | {r['control_id']} | `{r['variant']}` | "
            f"{100.0 * r['sr_clean']:.1f}% | {100.0 * r['sr_pert_base']:.1f}% | "
            f"{100.0 * r['sr_3a_fixed']:.1f}% | {reng_s} | {mp_s} | **{r['verdict_3a']}** |"
        )
    return "\n".join(lines) + "\n"


# Only deployable zero-training fixes (not diagnostic ablation controls like `punct_only` or
# `p100_small_noise` / single-view occlusion) may clear an operator as `[Type A]` in Layer 3 fusion.
DEPLOYABLE_3A_FIX_VARIANTS: dict[str, frozenset[str]] = {
    "3A-1": frozenset({"distractor_normalized"}),
    "3A-2": frozenset({
        "delay3_h1_naive",
        "delay3_h4_naive",
        "delay3_h4_drop_stale",
        "delay5_h1_drop_stale",
        "delay5_h4_ensemble",
    }),
    "3A-3": frozenset({"p100_clean_hold", "p100_train_mean"}),
    "3A-4": frozenset(),
}


def merge_stage3a_and_3d_reports(
    *,
    stage3a_report: Mapping[str, Any] | None,
    stage3d_reports: Sequence[Mapping[str, Any]],
    manifest_v2_sha256: str,
    model_io_contracts_ref: str = "artifacts/model_io_contracts.json",
    paradigm_by_model: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Fuse Stage 3A control records and Stage 3D-Zero white-box JSONs into one Layer 3 report."""
    paradigms = dict(paradigm_by_model or {})
    # Group Stage 3A records per (model, operator), selecting best R_eng strictly among deployable fixes.
    stage3a_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    if stage3a_report:
        grouped_3a: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for rec in stage3a_report.get("records", []):
            key = (str(rec["model"]), str(rec["operator"]))
            grouped_3a.setdefault(key, []).append(dict(rec))
        for key, recs in grouped_3a.items():
            ctrl_id = str(recs[0].get("control_id", ""))
            allowed_fixes = DEPLOYABLE_3A_FIX_VARIANTS.get(ctrl_id, frozenset())
            deployable = [
                r for r in recs
                if str(r.get("variant")) in allowed_fixes and r.get("r_eng") is not None
            ]
            if deployable:
                best = max(deployable, key=lambda r: float(r["r_eng"]))
                best_r_eng = best["r_eng"]
                best_verdict = best["verdict_3a"]
                best_pass_to_3b = best["pass_to_3b"]
            else:
                best = recs[0]
                best_r_eng = None
                if all(r.get("verdict_3a") == "NC" for r in recs):
                    best_verdict = "NC"
                    best_pass_to_3b = False
                elif all(r.get("verdict_3a") == "Not-Affected" for r in recs) or (
                    float(best["sr_clean"]) - float(best["sr_pert_base"]) + 1e-12 < 0.10
                ):
                    best_verdict = "Not-Affected"
                    best_pass_to_3b = False
                else:
                    best_verdict = "Pending-3B"
                    best_pass_to_3b = True
            stage3a_by_key[key] = {
                "best_variant": best["variant"] if deployable else None,
                "control_id": ctrl_id,
                "severity": best["severity"],
                "sr_clean": best["sr_clean"],
                "sr_pert_base": best["sr_pert_base"],
                "sr_3a_fixed": best["sr_3a_fixed"] if deployable else best["sr_pert_base"],
                "r_eng": best_r_eng,
                "r_eng_ci95": best["r_eng_ci95"] if deployable else None,
                "mcnemar_p": best["mcnemar_p"] if deployable else None,
                "verdict_3a": best_verdict,
                "pass_to_3b": best_pass_to_3b,
                "n_variants": len(recs),
                "variants": recs,
            }

    stage3d_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for rep in stage3d_reports:
        for attr in rep.get("attributions", []):
            key = (str(attr["model"]), str(attr["operator"]))
            if attr.get("paradigm"):
                paradigms.setdefault(str(attr["model"]), str(attr["paradigm"]))
            stage3d_by_key[key] = dict(attr)

    all_keys = sorted(set(stage3a_by_key.keys()) | set(stage3d_by_key.keys()))
    attributions: list[dict[str, Any]] = []
    for model, operator in all_keys:
        s3a = stage3a_by_key.get((model, operator))
        s3d_entry = stage3d_by_key.get((model, operator))
        attributions.append(
            build_attribution_entry(
                model=model,
                paradigm=paradigms.get(model, "unknown"),
                operator=operator,
                layer2_class=str(s3d_entry.get("layer2_class", "Class I")) if s3d_entry else "Class I",
                stage3a=s3a,
                stage3b=s3d_entry.get("stage3b") if s3d_entry else None,
                stage3c=s3d_entry.get("stage3c") if s3d_entry else None,
                stage3d_whitebox=s3d_entry.get("stage3d_whitebox") if s3d_entry else None,
            )
        )

    return build_layer3_attribution_report(
        attributions,
        manifest_v2_sha256=manifest_v2_sha256,
        model_io_contracts_ref=model_io_contracts_ref,
    )

