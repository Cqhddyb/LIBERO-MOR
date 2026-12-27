"""Fail-closed OOD exposure provenance gate.

The existing VLA-Diag OOD manifest marks held-out *operators* such as
compression and camera shake.  That is not the same as proving that an object
or task identity was unseen during pretraining/finetuning.  This package makes
that distinction executable and prevents architecture-vs-exposure claims until
there is a verified exposure ledger and a matched seen/unseen pair design.

No rollout or model score is produced here.  The output is an audit receipt for
the benchmark specification and its provenance boundary.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-ood-exposure-provenance-gate-v1"
EXPERIMENT = "codex-084-ood-exposure-provenance-gate"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}
VALID_STATUS = frozenset({"seen", "unseen", "unknown"})
VALID_SCOPE = frozenset({"object_identity", "task_template", "scene", "operator", "language_pool"})


class ExposureGateError(ValueError):
    """Raised when an OOD provenance contract is malformed."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ExposureGateError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def file_digest(path: Path) -> str:
    hasher = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ExposureGateError(f"cannot read JSON: {path}: {exc}") from exc


def _token(value: Any, field: str) -> str:
    _need(isinstance(value, str) and value == value.strip() and value, f"{field} must be a non-empty string")
    return value


def _hash_list(value: Any, field: str) -> list[str]:
    _need(isinstance(value, list) and value, f"{field} must be a non-empty list")
    result = [_token(item, f"{field} item") for item in value]
    _need(len(result) == len(set(result)), f"{field} contains duplicates")
    return result


def validate_exposure_ledger(ledger: Mapping[str, Any]) -> dict[str, Any]:
    """Check declaration syntax only. No URI is opened; no training history is certified."""
    _need(ledger.get("schema") == "vla-diag-exposure-ledger-v1", "exposure ledger schema drift")
    models = ledger.get("models")
    _need(isinstance(models, list) and models, "exposure ledger models must be non-empty")
    ids: set[str] = set()
    records_seen: set[tuple[str, str, str]] = set()
    for model in models:
        _need(isinstance(model, Mapping), "model record must be an object")
        model_id = _token(model.get("model_id"), "model_id")
        _need(model_id not in ids, f"duplicate model_id: {model_id}")
        ids.add(model_id)
        records = model.get("exposures")
        _need(isinstance(records, list) and records, f"model {model_id} exposures must be non-empty")
        for record in records:
            _need(isinstance(record, Mapping), f"model {model_id} exposure must be an object")
            scope = _token(record.get("scope"), "exposure scope")
            _need(scope in VALID_SCOPE, f"invalid exposure scope: {scope}")
            entity = _token(record.get("entity_id"), "exposure entity_id")
            status = _token(record.get("status"), "exposure status")
            _need(status in VALID_STATUS, f"invalid exposure status: {status}")
            key = (model_id, scope, entity)
            _need(key not in records_seen, f"duplicate exposure record: {key}")
            records_seen.add(key)
            evidence = record.get("evidence")
            if status in {"seen", "unseen"}:
                _need(isinstance(evidence, list) and evidence, f"verified {status} record needs evidence: {key}")
                for item in evidence:
                    _need(isinstance(item, Mapping), "exposure evidence must be an object")
                    _token(item.get("kind"), "evidence kind")
                    _token(item.get("uri"), "evidence uri")
                    _token(item.get("sha256"), "evidence sha256")
                    _need(re.fullmatch(r"[0-9a-f]{64}", item["sha256"]) and len(set(item["sha256"])) > 1,
                          "evidence sha256 must be non-placeholder lowercase hex")
                _need(record.get("verification") == "audited", f"{status} exposure must be audited: {key}")
            else:
                _need(record.get("verification") in {"unknown", "not_audited"},
                      f"unknown exposure must not be marked audited: {key}")
    return dict(ledger)


def validate_matched_pairs(pairs: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    ids: set[str] = set()
    for pair in pairs:
        _need(isinstance(pair, Mapping), "matched pair must be an object")
        pair_id = _token(pair.get("pair_id"), "pair_id")
        _need(pair_id not in ids, f"duplicate pair_id: {pair_id}")
        ids.add(pair_id)
        for field in ("clean_eval_id", "ood_eval_id", "seen_entity_id", "unseen_entity_id", "action_structure_id", "geometry_hash"):
            _token(pair.get(field), field)
        _need(re.fullmatch(r"[0-9a-f]{64}", pair["geometry_hash"]) and len(set(pair["geometry_hash"])) > 1,
              "geometry hash must be non-placeholder lowercase hex")
        _need(pair.get("clean_eval_id") != pair.get("ood_eval_id"), "clean and OOD eval ids must differ")
        _need(pair.get("seen_entity_id") != pair.get("unseen_entity_id"), "seen and unseen entities must differ")
        _need(pair.get("same_task_geometry") is True, f"pair {pair_id} must preserve task geometry")
        _need(pair.get("same_init_seed") is True, f"pair {pair_id} must preserve init seed")
        _need(pair.get("same_budget") is True, f"pair {pair_id} must preserve budget")
        _need(pair.get("condition_hidden_from_policy") is True, f"pair {pair_id} condition must be hidden")
        result.append(dict(pair))
    return result


def _manifest_summary(manifest: Mapping[str, Any]) -> dict[str, Any]:
    _need(isinstance(manifest, Mapping), "manifest must be an object")
    benchmark = manifest.get("benchmark")
    _need(isinstance(benchmark, Mapping), "manifest benchmark metadata missing")
    entries = manifest.get("entries")
    _need(isinstance(entries, list), "manifest entries missing")
    sealed_hits: list[tuple[str, int]] = []
    held_out_rows = 0
    held_out_ops: set[str] = set()
    suites: set[str] = set()
    for row in entries:
        _need(isinstance(row, Mapping), "manifest entry must be an object")
        suite = row.get("suite")
        task_id = row.get("task_id")
        if isinstance(suite, str):
            suites.add(suite)
        if suite == "libero_object" and task_id in SEALED_LIBERO_OBJECT_TASKS:
            sealed_hits.append((suite, int(task_id)))
        if row.get("held_out_ood") is True:
            held_out_rows += 1
            perturbation = row.get("perturbation")
            if isinstance(perturbation, Mapping) and isinstance(perturbation.get("type"), str):
                held_out_ops.add(perturbation["type"])
    _need(not sealed_hits, f"sealed LIBERO object tasks present: {sealed_hits}")
    declared_ops = benchmark.get("held_out_ood_ops", [])
    _need(isinstance(declared_ops, list), "manifest held_out_ood_ops must be a list")
    return {
        "schema_version": manifest.get("schema_version"),
        "benchmark_name": benchmark.get("name"),
        "manifest_artifact_type": benchmark.get("artifact_type"),
        "contains_rollouts": benchmark.get("contains_rollouts"),
        "suites": sorted(suites),
        "entry_count": len(entries),
        "held_out_ood_rows": held_out_rows,
        "held_out_ood_ops_observed": sorted(held_out_ops),
        "held_out_ood_ops_declared": sorted(str(item) for item in declared_ops),
        "sealed_libero_object_tasks_present": sealed_hits,
    }


def build_audit(
    *,
    manifest_path: Path,
    exposure_ledger: Mapping[str, Any] | None = None,
    matched_pairs: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    manifest_path = manifest_path.expanduser().resolve()
    _need(manifest_path.is_file(), f"manifest does not exist: {manifest_path}")
    manifest = _read_json(manifest_path)
    summary = _manifest_summary(manifest)
    ledger_summary: dict[str, Any]
    if exposure_ledger is None:
        ledger_summary = {"status": "missing", "model_count": 0, "verified_records": 0}
    else:
        checked = validate_exposure_ledger(exposure_ledger)
        verified_records = sum(
            1
            for model in checked["models"]
            for record in model["exposures"]
            if record.get("status") in {"seen", "unseen"} and record.get("verification") == "audited"
        )
        ledger_summary = {
            "status": "declarations_only",
            "model_count": len(checked["models"]),
            "declared_records": verified_records,
            "verified_records": 0,
            "ledger_sha256": digest(checked),
        }
    pair_summary: dict[str, Any]
    if matched_pairs is None:
        pair_summary = {"status": "missing", "pair_count": 0}
    else:
        pairs = validate_matched_pairs(matched_pairs)
        pair_summary = {"status": "declarations_only", "pair_count": len(pairs), "pairs_sha256": digest(pairs)}

    blockers: list[str] = []
    if summary["held_out_ood_rows"] == 0:
        blockers.append("manifest has no held_out_ood rows")
    if exposure_ledger is None:
        blockers.append("audited model/object exposure ledger is missing")
    if not matched_pairs:
        blockers.append("matched seen/unseen pair ledger is missing")
    if exposure_ledger is not None or matched_pairs is not None:
        blockers.append("v1 declarations cannot bind a checkpoint, audited samples and both evaluation requests")
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "manifest": {
            "path": str(manifest_path),
            "sha256": file_digest(manifest_path),
            "summary": summary,
        },
        "exposure_ledger": ledger_summary,
        "matched_pairs": pair_summary,
        "claims": {
            "held_out_operator_claim_allowed": summary["held_out_ood_rows"] > 0,
            "object_identity_unseen_claim_allowed": False,
            "architecture_vs_exposure_conclusion_allowed": False,
            "reason": "Architecture-vs-exposure requires matched equal-budget repair outcomes; this audit is specification/provenance only.",
        },
        "blocking_reasons": blockers,
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "official_score_imported": False,
        "sealed_holdout_touched": False,
        "status": "blocked_missing_exposure_provenance",
    }
    body["audit_sha256"] = digest(body)
    return body


def validate_audit(audit: Mapping[str, Any]) -> bool:
    _need(audit.get("protocol") == PROTOCOL, "audit protocol drift")
    _need(audit.get("experiment") == EXPERIMENT, "audit experiment drift")
    _need(audit.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(audit.get("sealed_holdout_touched") is False, "sealed holdout touched")
    _need(audit.get("official_score_imported") is False, "official score imported")
    _need(audit.get("claims", {}).get("architecture_vs_exposure_conclusion_allowed") is False,
          "architecture claim must remain blocked at provenance stage")
    _need(audit.get("claims", {}).get("object_identity_unseen_claim_allowed") is False,
          "v1 has no verified target-pair evidence")
    _need(audit.get("status") == "blocked_missing_exposure_provenance" and
          isinstance(audit.get("blocking_reasons"), list) and audit["blocking_reasons"], "missing blockers")
    _need(audit.get("physical_trials") == audit.get("model_scores") == 0 and
          audit.get("exposure_ledger", {}).get("verified_records") == 0, "invented evidence or scores")
    summary = audit.get("manifest", {}).get("summary", {})
    held, n = summary.get("held_out_ood_rows"), summary.get("entry_count")
    _need(type(held) is int and type(n) is int and 0 <= held <= n and
          summary.get("sealed_libero_object_tasks_present") == [] and
          audit["claims"].get("held_out_operator_claim_allowed") is (held > 0), "inconsistent manifest claim")
    observed = audit.get("audit_sha256")
    _need(isinstance(observed, str), "audit_sha256 missing")
    _need(observed == digest({key: value for key, value in audit.items() if key != "audit_sha256"}), "audit digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--exposure-ledger", type=Path)
    parser.add_argument("--matched-pairs", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    ledger = _read_json(args.exposure_ledger) if args.exposure_ledger else None
    pairs_raw = _read_json(args.matched_pairs) if args.matched_pairs else None
    pairs = pairs_raw.get("pairs") if isinstance(pairs_raw, Mapping) else pairs_raw
    _need(pairs is None or isinstance(pairs, list), "matched-pairs JSON must be a list or an object with pairs")
    audit = build_audit(manifest_path=args.manifest, exposure_ledger=ledger, matched_pairs=pairs)
    validate_audit(audit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(audit, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": audit["status"], "held_out_ood_rows": audit["manifest"]["summary"]["held_out_ood_rows"], "out": str(args.out)}, sort_keys=True))
    return 0 if audit["status"] != "blocked_missing_exposure_provenance" else 2


if __name__ == "__main__":
    raise SystemExit(main())
