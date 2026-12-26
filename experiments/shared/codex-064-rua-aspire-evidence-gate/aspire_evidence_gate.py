"""Fail-closed evidence gate for a RoboRSIBench/ASPIRE RUA episode.

The public ASPIRE policy interface is useful because it exposes a reproducible
Playground -> frozen Exam lifecycle, explicit model-usage boundaries, a frozen
skill manifest, and independent service snapshots. This module consumes those
artifacts as evidence only. It never imports an official ASPIRE score and it
never decides strict/strict20/relaxed/weak success; those remain owned by the
VLA-Diag checker and replay gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PREFLIGHT_DIR = ROOT / "codex-049-rua-aspire-policy-preflight"
if str(PREFLIGHT_DIR) not in sys.path:
    sys.path.insert(0, str(PREFLIGHT_DIR))
import aspire_policy_preflight as preflight  # noqa: E402

PROTOCOL = "vla-diag-rua-roborsibench-aspire-evidence-gate-v1"
EXPERIMENT = "codex-064-rua-aspire-evidence-gate"
EXPECTED_UPSTREAM = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
EXPECTED_ENTRYPOINT = "policy.py:Policy(BasePolicy)"
PHASES = ("playground", "exam")
SUPPORTED_PROTOCOLS = ("zero-shot", "direct", "transfer")
RUN_DECLARATIONS = ("done", "give_up", "timeout", "crash")
EXAM_FORBIDDEN_OPS = {"reset", "skill_write", "skill_create", "submit", "finish", "coordinator"}
VALID_SERVICE_STATES = {"healthy", "ready", "ok", "running"}
GATEWAY_METHODS = {"api.model.open", "api.model.coding"}
POLICY_METHODS = {"api.model.request", "api.model.request.attempt", "api.model.report"}
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}


class EvidenceGateError(ValueError):
    """Raised when an ASPIRE evidence bundle cannot pass the static gate."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise EvidenceGateError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def bytes_digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceGateError(f"cannot read JSON artifact {path}: {exc}") from exc
    _need(isinstance(value, dict), f"JSON artifact {path} must be an object")
    return value


def _read_manifest(path: Path | None) -> tuple[str | None, str | None]:
    if path is None:
        return None, None
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise EvidenceGateError(f"cannot read frozen manifest {path}: {exc}") from exc
    _need(bool(raw.strip()), "frozen manifest is empty")
    return raw.decode("utf-8", errors="strict"), bytes_digest(raw)


def _token(value: Any, field: str) -> str:
    _need(isinstance(value, str) and value and value == value.strip(), f"{field} must be a non-empty string")
    return value


def _validate_preflight(receipt: Mapping[str, Any], policy_root: Path) -> dict[str, Any]:
    _need(receipt.get("status") == "passed", "ASPIRE policy preflight is not passed")
    _need(receipt.get("sealed_holdout_touched") is False, "preflight sealed_holdout_touched must be false")
    observed_root = Path(str(receipt.get("policy_root", ""))).expanduser().resolve()
    _need(observed_root == policy_root, "preflight policy_root does not match evidence policy_root")
    official = receipt.get("official_upstream")
    if isinstance(official, Mapping):
        _need(official.get("observed_commit") == EXPECTED_UPSTREAM,
              "preflight observed upstream commit drift")
    _need(receipt.get("receipt_sha256") is not None, "preflight receipt_sha256 is required")
    # When this is a full Codex 049 receipt, re-run its exact digest and field gate.
    if "protocol" in receipt:
        try:
            preflight.validate_receipt(receipt)
        except Exception as exc:
            raise EvidenceGateError(f"invalid Codex 049 preflight receipt: {exc}") from exc
    return dict(receipt)


def _validate_plan(plan: Mapping[str, Any], request: Mapping[str, Any], phase: str) -> None:
    _need(isinstance(plan, Mapping), "plan.json must be an object")
    for field in ("protocol", "scene", "target"):
        _need(plan.get(field) == request[field], f"plan.{field} does not match request")
    if "phase" in plan:
        _need(plan["phase"] == phase, "plan.phase does not match request phase")
    if "upstream_commit" in plan:
        _need(plan["upstream_commit"] == EXPECTED_UPSTREAM, "plan upstream commit drift")
    if "policy_entrypoint" in plan:
        _need(plan["policy_entrypoint"] == EXPECTED_ENTRYPOINT, "plan policy entrypoint drift")
    if request["protocol"] == "zero-shot":
        _need(phase == "exam", "zero-shot only supports an exam phase")
        _need(
            plan.get("input_version") in {"baseline", "initial", "baseline_policy"}
            or plan.get("baseline_ref")
            or plan.get("baseline") is True,
            "zero-shot plan lacks an explicit baseline input reference",
        )
    elif phase == "exam":
        _need(plan.get("playground_ref") or plan.get("frozen_from") or plan.get("skill_manifest_sha256"),
              "exam plan lacks a frozen Playground/source reference")
    if request["protocol"] == "transfer":
        _need(plan.get("depends_on") or plan.get("source_target") or plan.get("playground_ref"),
              "transfer plan lacks an explicit source/dependency reference")


def _event_name(event: Any) -> str | None:
    if isinstance(event, str):
        return event
    if not isinstance(event, Mapping):
        return None
    for key in ("op", "kind", "event", "method", "type"):
        value = event.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _run_events(run: Mapping[str, Any]) -> list[Any]:
    events = run.get("events", run.get("trace", []))
    _need(isinstance(events, list), "run receipt events/trace must be a list")
    return events


def _validate_run(run: Mapping[str, Any], phase: str) -> dict[str, Any]:
    _need(isinstance(run, Mapping), "run receipt must be an object")
    declaration = run.get("declaration")
    if isinstance(declaration, Mapping):
        declaration = declaration.get("kind") or declaration.get("status")
    _need(declaration in RUN_DECLARATIONS,
          "run.declaration must be one of done/give_up/timeout/crash")
    events = _run_events(run)
    names = [name for name in (_event_name(event) for event in events) if name]
    forbidden = sorted(set(names) & EXAM_FORBIDDEN_OPS) if phase == "exam" else []
    _need(not forbidden, f"exam contains forbidden lifecycle operations: {forbidden}")
    return {
        "declaration": declaration,
        "event_count": len(events),
        "event_names": names,
        "exam_forbidden_ops": forbidden,
    }


def _usage_rows(value: Any, source: str) -> list[Mapping[str, Any]]:
    _need(isinstance(value, list), f"model-usage by_source.{source} must be a list")
    rows: list[Mapping[str, Any]] = []
    for index, row in enumerate(value):
        _need(isinstance(row, Mapping), f"model-usage {source}[{index}] must be an object")
        rows.append(row)
    return rows


def _validate_model_usage(usage: Mapping[str, Any]) -> dict[str, Any]:
    _need(isinstance(usage, Mapping), "model-usage.json must be an object")
    by_source = usage.get("by_source")
    _need(isinstance(by_source, Mapping), "model-usage.json must contain by_source")
    _need("gateway" in by_source and "policy" in by_source,
          "model-usage must expose gateway and policy boundaries")
    _need(set(by_source).issubset({"gateway", "policy"}),
          "model-usage contains an unowned source boundary")
    gateway = _usage_rows(by_source["gateway"], "gateway")
    policy = _usage_rows(by_source["policy"], "policy")
    for row in gateway:
        method = row.get("method")
        _need(method in GATEWAY_METHODS, f"gateway usage method is not api.model.open/coding: {method}")
    seen_attempts: set[tuple[str, int]] = set()
    for row in policy:
        method = row.get("method")
        _need(method in POLICY_METHODS, f"policy usage method is not an external request attempt: {method}")
        request_id = row.get("request_id")
        attempt = row.get("attempt", 0)
        _need(isinstance(request_id, str) and request_id, "policy usage requires request_id")
        _need(isinstance(attempt, int) and not isinstance(attempt, bool) and attempt >= 0,
              "policy usage attempt must be a non-negative integer")
        key = (request_id, attempt)
        _need(key not in seen_attempts, f"duplicate policy model attempt: {key}")
        seen_attempts.add(key)
        if "status" in row:
            _need(row["status"] in {"completed", "failed", "timeout", "cancelled"},
                  f"unknown policy request status: {row['status']}")
    return {
        "gateway_calls": len(gateway),
        "policy_attempts": len(policy),
        "policy_request_keys": [[request_id, attempt] for request_id, attempt in sorted(seen_attempts)],
    }


def _validate_services(ports: Mapping[str, Any], health: Mapping[str, Any]) -> dict[str, Any]:
    _need(isinstance(ports, Mapping), "ports.json must be an object")
    _need(isinstance(health, Mapping), "service-health receipt must be an object")
    required = ("sam3", "contact_graspnet")
    normalized: dict[str, Any] = {}
    values: list[int] = []
    for name in required:
        port = ports.get(name)
        _need(isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535,
              f"ports.{name} must be a valid TCP port")
        values.append(port)
        item = health.get(name)
        _need(isinstance(item, Mapping), f"service health missing {name}")
        state = item.get("status") or item.get("state")
        _need(state in VALID_SERVICE_STATES, f"service {name} is not healthy: {state}")
        if "port" in item:
            _need(item["port"] == port, f"service health port mismatch for {name}")
        normalized[name] = {"port": port, "status": state}
    _need(len(set(values)) == len(values), "sam3 and contact_graspnet ports must be distinct")
    return normalized


def _validate_skill_provenance(run: Mapping[str, Any], manifest_digest: str | None, phase: str, protocol: str) -> dict[str, Any]:
    provenance = run.get("skill_provenance", {})
    _need(isinstance(provenance, Mapping), "run.skill_provenance must be an object")
    reads = provenance.get("downstream_reads", provenance.get("reads", []))
    _need(isinstance(reads, list), "skill_provenance.downstream_reads must be a list")
    matched = []
    for row in reads:
        if isinstance(row, Mapping):
            hit = row.get("manifest_match", row.get("matched", row.get("used", False)))
            if hit is True:
                matched.append(row)
        elif row is True:
            matched.append(row)
    declared = provenance.get("manifest_sha256")
    if manifest_digest is not None and declared is not None:
        _need(declared == manifest_digest, "skill provenance manifest digest mismatch")
    if phase == "exam" and protocol != "zero-shot":
        _need(manifest_digest is not None, "exam requires behavior/frozen-manifest.sha256")
        _need(bool(matched), "exam requires a downstream skill read matched to the frozen manifest")
    return {
        "manifest_present": manifest_digest is not None,
        "manifest_sha256": manifest_digest,
        "downstream_read_count": len(reads),
        "matched_downstream_read_count": len(matched),
        "experience_source": "baseline" if protocol == "zero-shot" else "frozen_playground",
        "skill_read_required": phase == "exam" and protocol != "zero-shot",
    }


def build_evidence_receipt(*, request: Mapping[str, Any], policy_root: Path,
                           preflight_receipt: Mapping[str, Any], plan: Mapping[str, Any],
                           model_usage: Mapping[str, Any], manifest_text: str | None,
                           manifest_digest: str | None, ports: Mapping[str, Any],
                           service_health: Mapping[str, Any], run: Mapping[str, Any]) -> dict[str, Any]:
    _need(set(request) == {"protocol", "phase", "scene", "target", "seed"},
          "request fields must be protocol/phase/scene/target/seed")
    protocol = _token(request["protocol"], "request.protocol")
    phase = _token(request["phase"], "request.phase")
    _need(protocol in SUPPORTED_PROTOCOLS, "request.protocol must be zero-shot, direct, or transfer")
    _need(phase in PHASES, "request.phase must be playground or exam")
    _token(request["scene"], "request.scene")
    _token(request["target"], "request.target")
    _need(isinstance(request["seed"], int) and not isinstance(request["seed"], bool),
          "request.seed must be an integer")
    policy_root = policy_root.expanduser().resolve()
    _need(policy_root.is_dir(), "policy root does not exist")
    if manifest_text is None:
        _need(manifest_digest is None, "manifest_digest cannot be supplied without manifest_text")
    else:
        _need(manifest_digest == bytes_digest(manifest_text.encode("utf-8")),
              "manifest_text and manifest_digest do not match")
    preflight_obj = _validate_preflight(preflight_receipt, policy_root)
    _validate_plan(plan, request, phase)
    usage_summary = _validate_model_usage(model_usage)
    run_summary = _validate_run(run, phase)
    service_summary = _validate_services(ports, service_health)
    skill_summary = _validate_skill_provenance(run, manifest_digest, phase, protocol)
    official = preflight_obj.get("official_upstream", {})
    observed_commit = official.get("observed_commit", EXPECTED_UPSTREAM) if isinstance(official, Mapping) else EXPECTED_UPSTREAM
    _need(observed_commit == EXPECTED_UPSTREAM, "official ASPIRE upstream commit drift")
    entrypoint = preflight_obj.get("entrypoint")
    _need(entrypoint in (None, {}, EXPECTED_ENTRYPOINT, "policy.py:Policy(BasePolicy)"),
          "ASPIRE policy entrypoint drift")
    declaration = run_summary["declaration"]
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "ready_for_independent_checker",
        "request": dict(request),
        "phase": {
            "name": phase,
            "score_eligible": phase == "exam",
            "official_declaration": declaration,
            "official_declaration_is_score": False,
        },
        "provenance": {
            "policy_root": str(policy_root),
            "official_upstream_commit": EXPECTED_UPSTREAM,
            "policy_entrypoint": EXPECTED_ENTRYPOINT,
            "preflight_receipt_sha256": preflight_obj.get("receipt_sha256"),
            "plan_sha256": digest(plan),
            "model_usage_sha256": digest(model_usage),
            "frozen_manifest_snapshot_sha256": manifest_digest,
            "ports_sha256": digest(ports),
            "service_health_sha256": digest(service_health),
            "run_sha256": digest(run),
        },
        "checks": {
            "policy_preflight": True,
            "plan_binding": True,
            "model_usage_boundary": usage_summary,
            "service_health": service_summary,
            "skill_provenance": skill_summary,
            "exam_lifecycle": phase != "exam" or not run_summary["exam_forbidden_ops"],
            "official_declaration_present": True,
        },
        "admission": {
            "ready_for_independent_checker": True,
            "requires_independent_vla_diag_checker": True,
            "requires_strict_strict20_relaxed_weak": True,
            "requires_cpu_no_render_replay": True,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
    }
    body["receipt_sha256"] = digest(body)
    return body


def evaluate_evidence(**kwargs: Any) -> dict[str, Any]:
    try:
        return build_evidence_receipt(**kwargs)
    except EvidenceGateError as exc:
        return {
            "protocol": PROTOCOL,
            "experiment": EXPERIMENT,
            "status": "rejected",
            "error": str(exc),
            "score_boundary": dict(SCORE_BOUNDARY),
            "sealed_holdout_touched": False,
        }


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "evidence protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "evidence experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    if receipt.get("status") == "rejected":
        _need(isinstance(receipt.get("error"), str) and receipt["error"], "rejected receipt lacks an error")
        return True
    _need(receipt.get("status") == "ready_for_independent_checker", "unexpected evidence status")
    _need(receipt.get("admission", {}).get("official_score_imported") is False,
          "official score cannot enter evidence gate")
    digest_value = receipt.get("receipt_sha256")
    _need(isinstance(digest_value, str), "receipt_sha256 missing")
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    _need(digest_value == digest(body), "evidence receipt digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-root", type=Path, required=True)
    parser.add_argument("--preflight-receipt", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--model-usage", type=Path, required=True)
    parser.add_argument("--ports", type=Path, required=True)
    parser.add_argument("--service-health", type=Path, required=True)
    parser.add_argument("--run-receipt", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--protocol", choices=SUPPORTED_PROTOCOLS, required=True)
    parser.add_argument("--phase", choices=PHASES, required=True)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest_text, manifest_digest = _read_manifest(args.manifest)
    receipt = evaluate_evidence(
        request={"protocol": args.protocol, "phase": args.phase, "scene": args.scene,
                 "target": args.target, "seed": args.seed},
        policy_root=args.policy_root,
        preflight_receipt=_read_json(args.preflight_receipt),
        plan=_read_json(args.plan),
        model_usage=_read_json(args.model_usage),
        manifest_text=manifest_text,
        manifest_digest=manifest_digest,
        ports=_read_json(args.ports),
        service_health=_read_json(args.service_health),
        run=_read_json(args.run_receipt),
    )
    validate_receipt(receipt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "out": str(args.out)}, sort_keys=True))
    return 0 if receipt["status"] != "rejected" else 2


if __name__ == "__main__":
    raise SystemExit(main())
