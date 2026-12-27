"""Normalize a RoboRSIBench/ASPIRE run into a score-free VLA-Diag receipt.

The public ASPIRE policy library gives us a mature execution lifecycle and
provenance artifacts.  This adapter consumes those artifacts without importing
policy code and without using ASPIRE's ``done()``, ``report.json`` score, or
model-usage totals as a VLA-Diag label.  It is deliberately fail-closed: a
receipt can become a candidate for independent VLA-Diag scoring only after the
host condition receipt, physical checker, and CPU/no-render replay are all
present.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable, Mapping, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "codex-083-rua-aspire-host-condition-proxy"))
import aspire_host_condition_proxy as host

PROTOCOL = "vla-diag-rua-roborsibench-aspire-run-evidence-normalizer-v1"
EXPERIMENT = "codex-090-rua-aspire-run-evidence-normalizer"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
REQUIRED_ARTIFACTS = ("plan.json", "report.json", "model-usage.json")
MANIFEST_RELATIVE = "behavior/frozen-manifest.sha256"
SCORE_BOUNDARY = {
    "official_score_imported": False,
    "vla_diag_score_emitted": False,
    "native_vla_leaderboard": False,
}


class NormalizationError(ValueError):
    """Raised when a run cannot be normalized without weakening a gate."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise NormalizationError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def file_digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise NormalizationError(f"cannot load JSON artifact {path}: {exc}") from exc


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _find_unique(root: Path, name: str) -> tuple[Path | None, list[str]]:
    candidates = sorted(p for p in root.rglob(name) if p.is_file())
    if not candidates:
        return None, []
    if len(candidates) > 1:
        return None, [_relative(p, root) for p in candidates]
    return candidates[0], []


def _find_manifest(root: Path) -> tuple[Path | None, list[str]]:
    candidates = sorted(p for p in root.rglob("frozen-manifest.sha256") if p.is_file())
    if not candidates:
        return None, []
    if len(candidates) > 1:
        return None, [_relative(p, root) for p in candidates]
    return candidates[0], []


def _artifact_record(path: Path, root: Path, *, kind: str) -> dict[str, Any]:
    return {
        "kind": kind,
        "relative_path": _relative(path, root),
        "bytes": path.stat().st_size,
        "sha256": file_digest(path),
    }


def _walk_mappings(value: Any, path: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], Mapping[str, Any]]]:
    if isinstance(value, Mapping):
        yield path, value
        for key, child in value.items():
            yield from _walk_mappings(child, (*path, str(key)))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk_mappings(child, (*path, str(index)))


def _stringify(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def find_sealed_hits(value: Any) -> list[dict[str, Any]]:
    """Find explicit libero_object task 7--9 mentions in run JSON."""
    hits: list[dict[str, Any]] = []
    pattern = re.compile(r"libero[_/ -]?object[^\n]{0,120}?\b(?:task[_/ -]?)?0*(7|8|9)\b", re.I)
    for path, mapping in _walk_mappings(value):
        text = _stringify(mapping)
        match = pattern.search(text)
        if match:
            hits.append({"path": ".".join(path), "task": int(match.group(1)), "text": text[:240]})
    if isinstance(value, str):
        match = pattern.search(value)
        if match:
            hits.append({"path": "<root>", "task": int(match.group(1)), "text": value[:240]})
    return hits


def _first_value(value: Any, names: set[str]) -> Any:
    for path, mapping in _walk_mappings(value):
        for key, candidate in mapping.items():
            if str(key).lower() in names and candidate not in (None, ""):
                return candidate
    return None


def _normalize_protocol(value: Any) -> str | None:
    if value is None:
        return None
    candidate = str(value).strip().lower().replace("_", "-")
    aliases = {"zero-shot": "zero-shot", "zeroshot": "zero-shot", "direct": "direct", "transfer": "transfer"}
    return aliases.get(candidate, candidate)


def extract_run_identity(plan: Mapping[str, Any], *, expected: Mapping[str, Any] | None = None) -> dict[str, Any]:
    protocol = _normalize_protocol(_first_value(plan, {"protocol"}))
    phase = _first_value(plan, {"phase", "stage"})
    scene = _first_value(plan, {"scene", "scene_name"})
    target = _first_value(plan, {"target", "target_id", "task", "task_id"})
    seed = _first_value(plan, {"seed", "seed_id"})
    identity = {
        "protocol": protocol,
        "phase": str(phase).lower() if phase is not None else None,
        "scene": scene,
        "target": target,
        "seed": seed,
    }
    _need(protocol in ("transfer", "direct", "zero-shot"), "unknown protocol")
    _need(identity["phase"] in ("playground", "exam"), "explicit phase required")
    _need(all(isinstance(x, str) and x.strip() for x in (scene, target)), "scene/target missing")
    _need(type(seed) is int and seed >= 0, "explicit episode seed required")
    # A multi-episode plan is not the plan of its first listed trial.
    for _, node in _walk_mappings(plan):
        for field in ("phase", "protocol", "target", "seed", "scene"):
            if field in node:
                found = _normalize_protocol(node[field]) if field == "protocol" else str(node[field]).lower()
                _need(found == str(identity[field]).lower(), f"conflicting {field} in plan; export one episode")
    if expected:
        for key, expected_value in expected.items():
            if expected_value is None:
                continue
            observed = identity.get(key)
            if observed is not None and str(observed) != str(expected_value):
                raise NormalizationError(f"plan {key} mismatch: expected {expected_value!r}, observed {observed!r}")
    return identity


def _official_declarations(report: Any) -> dict[str, Any]:
    interesting = {"done", "success", "status", "score", "reward", "accepted", "submit", "passed"}
    values: list[dict[str, Any]] = []
    for path, mapping in _walk_mappings(report):
        for key, value in mapping.items():
            if str(key).lower() in interesting:
                values.append({"path": ".".join((*path, str(key))), "value": value})
    return {
        "declarations": values[:100],
        "official_success_declared": any(
            item["value"] is True or str(item["value"]).lower() in {"success", "passed", "true"}
            for item in values
            if item["path"].rsplit(".", 1)[-1].lower() in {"done", "success", "passed", "accepted"}
        ),
        "official_score_present": any(
            item["path"].rsplit(".", 1)[-1].lower() in {"score", "reward"} for item in values
        ),
    }


def _model_usage_summary(value: Any) -> dict[str, Any]:
    by_source = value.get("by_source") if isinstance(value, Mapping) else None
    if not isinstance(by_source, Mapping):
        return {"present": True, "by_source_present": False, "sources": [], "double_counting_guard": "not_applicable"}
    sources = sorted(str(key) for key in by_source)
    return {
        "present": True,
        "by_source_present": True,
        "sources": sources,
        "gateway_present": "gateway" in by_source,
        "policy_present": "policy" in by_source,
        "double_counting_guard": "gateway_and_policy_are_recorded_separately",
    }


def _condition_receipt(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {"present": False, "valid": False, "errors": ["condition receipt missing"]}
    raw = _load_json(path)
    if not isinstance(raw, Mapping):
        return {"present": True, "valid": False, "errors": ["condition receipt must be an object"]}
    errors: list[str] = []
    condition_id = raw.get("condition_id", raw.get("condition"))
    if not isinstance(condition_id, str) or not condition_id:
        errors.append("condition_id missing")
    if type(raw.get("seed")) is not int:
        errors.append("seed must be an integer")
    if not isinstance(raw.get("paired_clean_id"), str) or not raw.get("paired_clean_id"):
        errors.append("paired_clean_id missing")
    hidden = raw.get("condition_hidden_from_policy") is True
    if not hidden or any(raw.get(k, True) is not True for k in ("hidden_from_policy", "condition_labels_hidden_from_policy")):
        errors.append("condition label is not explicitly hidden from policy")
    changed = None
    try:
        host.validate_receipt(raw)
        _need(raw.get("adapter_revision") == host.ADAPTER_REVISION, "unsupported action evidence format")
        _need(raw.get("event_log") == "condition-events.json", "expected sibling event log")
        events = _load_json(path.with_name("condition-events.json"))
        _need(isinstance(events, list) and events and len(events) == raw.get("event_count") and
              host.digest(events) == raw.get("events_sha256"), "empty or changed host event log")
        _need(all(isinstance(e, Mapping) and e.get("event_index") == i for i, e in enumerate(events)),
              "host event sequence mismatch")
        cond = raw.get("canonical_condition")
        _need(cond in host.PROXY_IMPLEMENTED and host.ALIASES.get(condition_id, condition_id) == cond,
              "condition mismatch")
        _need(all(isinstance(e.get("details"), Mapping) and
                  all(re.fullmatch(r"[0-9a-f]{64}", str(e.get(k))) for k in ("before_sha256", "after_sha256"))
                  for e in events), "invalid host event evidence")

        def differs(e):
            return e["before_sha256"] != e["after_sha256"]

        if cond == "clean":
            _need(any(e["event"] == "observation" for e in events) and not any(map(differs, events)),
                  "clean observation missing or modified")
            changed = 0
        else:
            if cond.startswith("vision_"):
                sources = {"observation"}
            elif cond.startswith("language_"):
                sources = {"task_context", "observation"}
            elif cond.startswith("proprio_"):
                sources = {"get_robot_state", "robot.get_state", "observation"}
            else:
                sources = {"action", "step", "robot.move_joints"}
            changed = sum(1 for e in events if e["event"] in sources and differs(e))
            delayed = cond == "action_delay" and any(e["event"] in sources and
                       e["details"].get("delay_s", 0) > 0 for e in events)
            _need(changed or delayed, "intervention not observed (no-op)")
    except (host.ProxyError, NormalizationError, KeyError, TypeError, ValueError) as exc:
        errors.append(str(exc))
    return {
        "present": True,
        "valid": not errors,
        "condition_id": condition_id,
        "seed": raw.get("seed"),
        "paired_clean_id": raw.get("paired_clean_id"),
        "hidden_from_policy": hidden,
        "events_sha256": raw.get("events_sha256"),
        "changed_events": changed,
        "receipt_sha256": file_digest(path),
        "relative_path": str(path),
        "errors": errors,
    }


def _gate_receipt(path: Path | None, *, gate: str, binding: str) -> dict[str, Any]:
    if path is None:
        return {"present": False, "passed": False, "gate": gate, "errors": [f"{gate} receipt missing"]}
    raw = _load_json(path)
    if not isinstance(raw, Mapping):
        return {"present": True, "passed": False, "gate": gate, "errors": [f"{gate} receipt must be an object"]}
    status = str(raw.get("status", raw.get("result", ""))).lower()
    passed = (status == "passed" and raw.get("passed", True) is True and raw.get("gate") == gate
              and raw.get("episode_binding_sha256") == binding
              and bool(re.fullmatch(r"[0-9a-f]{64}", str(raw.get("trace_sha256")))))
    return {
        "present": True,
        "passed": passed,
        "trace_sha256": raw.get("trace_sha256"),
        "gate": gate,
        "status": raw.get("status", raw.get("result")),
        "receipt_sha256": file_digest(path),
        "relative_path": str(path),
        "errors": [] if passed else [f"{gate} receipt is not passed"],
    }


def normalize_run(
    run_root: str | Path,
    *,
    condition_receipt: str | Path | None = None,
    checker_receipt: str | Path | None = None,
    replay_receipt: str | Path | None = None,
    expected_protocol: str | None = None,
    expected_phase: str | None = None,
    expected_scene: str | None = None,
    expected_target: str | None = None,
) -> dict[str, Any]:
    root = Path(run_root).expanduser().resolve()
    _need(root.is_dir(), f"run root does not exist: {root}")
    artifacts: dict[str, Path | None] = {}
    ambiguity: dict[str, list[str]] = {}
    for name in REQUIRED_ARTIFACTS:
        artifacts[name], candidates = _find_unique(root, name)
        if candidates:
            ambiguity[name] = candidates
    manifest, candidates = _find_manifest(root)
    if candidates:
        ambiguity[MANIFEST_RELATIVE] = candidates
    artifacts[MANIFEST_RELATIVE] = manifest

    errors: list[str] = []
    if ambiguity:
        errors.extend(f"ambiguous artifact {name}: {paths}" for name, paths in ambiguity.items())
    for name in REQUIRED_ARTIFACTS:
        if artifacts[name] is None:
            errors.append(f"required artifact missing: {name}")

    loaded: dict[str, Any] = {}
    for name in REQUIRED_ARTIFACTS:
        path = artifacts[name]
        if path is not None:
            try:
                loaded[name] = _load_json(path)
            except NormalizationError as exc:
                errors.append(str(exc))
    sealed_hits: list[dict[str, Any]] = []
    for name, value in loaded.items():
        sealed_hits.extend([{**hit, "artifact": name} for hit in find_sealed_hits(value)])
    if sealed_hits:
        errors.append("sealed libero_object tasks 7-9 are present in run evidence")

    identity: dict[str, Any] = {"protocol": None, "phase": None, "scene": None, "target": None, "seed": None}
    if isinstance(loaded.get("plan.json"), Mapping):
        try:
            identity = extract_run_identity(
                loaded["plan.json"],
                expected={
                    "protocol": _normalize_protocol(expected_protocol) if expected_protocol else None,
                    "phase": expected_phase,
                    "scene": expected_scene,
                    "target": expected_target,
                },
            )
        except NormalizationError as exc:
            errors.append(str(exc))
    else:
        errors.append("plan.json must contain an object")

    condition = _condition_receipt(Path(condition_receipt).expanduser().resolve() if condition_receipt else None)
    if condition_receipt and not condition["valid"]:
        errors.extend(condition["errors"])
    if not condition_receipt:
        errors.append("host condition receipt missing")

    if condition_receipt and condition.get("seed") != identity["seed"]:
        errors.append("host and plan seeds differ")
    if identity["phase"] == "exam" and identity["protocol"] in ("direct", "transfer"):
        if manifest is None or not manifest.read_bytes().strip():
            errors.append(f"required artifact missing or empty: {MANIFEST_RELATIVE}")
    binding = digest({"identity": identity, "host_receipt": condition.get("receipt_sha256"),
                      "artifacts": {k: file_digest(v) for k, v in artifacts.items() if v is not None}})
    official = _official_declarations(loaded.get("report.json", {}))
    usage = _model_usage_summary(loaded.get("model-usage.json", {}))
    checker = _gate_receipt(Path(checker_receipt).expanduser().resolve() if checker_receipt else None, gate="independent_physical_checker", binding=binding)
    replay = _gate_receipt(Path(replay_receipt).expanduser().resolve() if replay_receipt else None, gate="cpu_no_render_replay", binding=binding)

    if sealed_hits:
        status = "rejected"
    elif errors:
        status = "evidence_incomplete"
    elif identity["phase"] != "exam":
        status = "exposure_only"
    elif not (checker["passed"] and replay["passed"]):
        status = "ready_for_independent_checker"
    elif checker["trace_sha256"] != replay["trace_sha256"]:
        errors.append("checker and replay refer to different traces")
        status = "rejected"
    else:
        status = "ready_for_vla_diag_scoring"

    inventory = []
    kinds = {
        "plan.json": "official_plan",
        "report.json": "official_report",
        "model-usage.json": "model_usage",
        MANIFEST_RELATIVE: "frozen_skill_manifest",
    }
    for name, path in artifacts.items():
        if path is not None:
            inventory.append(_artifact_record(path, root, kind=kinds[name]))
    receipt = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "docs_url": DOC_URL,
        "run_root": str(root),
        "status": status,
        "run_identity": identity,
        "episode_binding_sha256": binding,
        "artifact_inventory": inventory,
        "condition": condition,
        "official_evidence": {
            "official_declarations": official,
            "model_usage": usage,
            "score_is_evidence_only": True,
        },
        "independent_gates": {
            "physical_checker": checker,
            "cpu_no_render_replay": replay,
            "candidate_score_eligible": status == "ready_for_vla_diag_scoring",
        },
        "sealed_holdout_touched": bool(sealed_hits),
        "sealed_holdout_hits": sealed_hits,
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "errors": errors,
    }
    receipt["receipt_sha256"] = digest(receipt)
    return receipt


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("physical_trials") == 0, "normalizer cannot emit physical trial count")
    _need(receipt.get("model_scores") == 0, "normalizer cannot emit model scores")
    if receipt.get("sealed_holdout_touched") is False:
        _need(not receipt.get("sealed_holdout_hits"), "sealed hit list inconsistent")
    observed = receipt.get("receipt_sha256")
    _need(isinstance(observed, str), "receipt_sha256 missing")
    expected = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    _need(observed == expected, "receipt digest drift")
    _need(receipt.get("status") in {"rejected", "exposure_only", "evidence_incomplete", "ready_for_independent_checker", "ready_for_vla_diag_scoring"}, "invalid status")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--condition-receipt", type=Path)
    parser.add_argument("--checker-receipt", type=Path)
    parser.add_argument("--replay-receipt", type=Path)
    parser.add_argument("--expected-protocol")
    parser.add_argument("--expected-phase")
    parser.add_argument("--expected-scene")
    parser.add_argument("--expected-target")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    receipt = normalize_run(
        args.run_root,
        condition_receipt=args.condition_receipt,
        checker_receipt=args.checker_receipt,
        replay_receipt=args.replay_receipt,
        expected_protocol=args.expected_protocol,
        expected_phase=args.expected_phase,
        expected_scene=args.expected_scene,
        expected_target=args.expected_target,
    )
    validate_receipt(receipt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "receipt_sha256": receipt["receipt_sha256"], "out": str(args.out)}, ensure_ascii=False, sort_keys=True))
    return 0 if receipt["status"] != "rejected" else 2


if __name__ == "__main__":
    raise SystemExit(main())
