"""Audit the public RoboRSIBench/ASPIRE run bundle before RUA admission.

This is the artifact-side half of the ASPIRE integration.  It deliberately
consumes the documented run outputs (plan, model-usage and frozen-manifest)
without importing the private RoboRSIBench runtime, launching a simulator, or
trusting an official success flag.  A passing receipt is evidence that a run
can be attached to the VLA-Diag RUA pilot; it is not a physical score.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any, Mapping


PROTOCOL = "vla-diag-rua-aspire-run-bundle-audit-v1"
DOCS_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
ASPIRE_UPSTREAM_REVISION = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SHA256_LINE = re.compile(r"^([0-9a-f]{64})(?:\s+|$)")
SEAL_RE = re.compile(r"libero[_-]?object[^0-9]{0,16}([789])", re.IGNORECASE)


class AuditError(ValueError):
    """Fail-closed bundle or receipt error."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _read_json(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AuditError(f"invalid JSON: {path}") from exc
    _need(isinstance(value, dict), f"JSON artifact must be an object: {path}")
    return value, raw


def _sha256_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _relative(path: Path, root: Path) -> str:
    try:
        rel = path.resolve(strict=True).relative_to(root.resolve(strict=True))
    except ValueError as exc:
        raise AuditError(f"artifact is outside run root: {path}") from exc
    _need(not rel.is_absolute(), "artifact path must be relative")
    return rel.as_posix()


def _resolve_artifact(root: Path, explicit: Path | None, names: tuple[str, ...], label: str, *, allow_external: bool = False) -> Path:
    if explicit is not None:
        path = explicit if explicit.is_absolute() else root / explicit
        path = path.resolve(strict=True)
        _need(path.is_file(), f"{label} is not a file: {path}")
        if not allow_external:
            _relative(path, root)
        return path
    candidates = sorted(
        p.resolve() for name in names for p in root.rglob(name)
        if p.is_file()
    )
    _need(candidates, f"missing {label} under {root}")
    _need(len(candidates) == 1,
         f"ambiguous {label}; pass an explicit path: {candidates}")
    return candidates[0]


def _contains_sealed_task(value: Any, path: tuple[str, ...] = ()) -> bool:
    if isinstance(value, Mapping):
        suite = None
        task_id = None
        for key in ("suite", "task_suite", "benchmark", "task_family", "dataset"):
            if key in value and isinstance(value[key], str):
                suite = value[key].lower()
                break
        for key in ("task_id", "task", "index"):
            if key in value and isinstance(value[key], int) and not isinstance(value[key], bool):
                task_id = value[key]
                break
        if suite == "libero_object" and task_id in {7, 8, 9}:
            return True
        for key, item in value.items():
            if isinstance(item, str) and SEAL_RE.search(item):
                return True
            if _contains_sealed_task(item, path + (str(key),)):
                return True
        return False
    if isinstance(value, list):
        return any(_contains_sealed_task(item, path + (str(i),))
                   for i, item in enumerate(value))
    if isinstance(value, str):
        return bool(SEAL_RE.search(value))
    return False


def _plan_summary(plan: Mapping[str, Any]) -> dict[str, Any]:
    _need(not _contains_sealed_task(plan),
         "bundle references permanently sealed libero_object task 7--9")
    summary: dict[str, Any] = {}
    for key in ("official_cli", "run_protocol", "protocol", "scene", "target",
                "plan_id", "task_id", "seed"):
        if key in plan and isinstance(plan[key], (str, int, float, bool)):
            summary[key] = plan[key]
    if "official_cli" in summary:
        _need(summary["official_cli"] == "roborsibench",
             "plan official_cli is not roborsibench")
    if "run_protocol" in summary:
        _need(summary["run_protocol"] in ("direct", "transfer"),
             "invalid RoboRSIBench run_protocol")
    return summary


def _usage_summary(usage: Mapping[str, Any]) -> dict[str, Any]:
    by_source = usage.get("by_source")
    if by_source is None:
        by_source = {key: usage[key] for key in ("gateway", "policy") if key in usage}
    _need(isinstance(by_source, Mapping) and by_source,
         "model-usage.json has no by_source usage ledger")
    sources: dict[str, int] = {}
    for source, entries in by_source.items():
        if isinstance(entries, (list, tuple, Mapping)):
            count = len(entries)
        elif entries is None:
            count = 0
        else:
            count = 1
        sources[str(source)] = count
    _need(any(name in sources for name in ("gateway", "policy")),
         "model-usage.json must expose gateway or policy usage")
    return {"sources": sources, "source_names": sorted(sources)}


def _frozen_manifest_summary(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    rows = [line.strip() for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
    _need(rows, "frozen manifest is empty")
    hashes = [SHA256_LINE.match(row).group(1) for row in rows if SHA256_LINE.match(row)]
    _need(len(hashes) == len(rows),
         "frozen manifest contains a non-sha256 line")
    return {"entries": len(rows), "sha256": _sha256_file(path)}


def _artifact(root: Path, path: Path, kind: str, *, scope: str = "run",
              base_root: Path | None = None) -> dict[str, Any]:
    path = path.resolve(strict=True)
    _need(path.is_file(), f"artifact is not a file: {path}")
    if scope == "external":
        relative = path.name
    else:
        relative = _relative(path, (base_root or root).resolve(strict=True))
    return {
        "kind": kind,
        "scope": scope,
        "path": relative,
        "bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
    }


def _policy_summary(policy_root: Path | None) -> dict[str, Any] | None:
    if policy_root is None:
        return None
    root = policy_root.resolve(strict=True)
    _need(root.is_dir(), f"policy root is not a directory: {root}")
    entry = root / "policy.py"
    _need(entry.is_file(), "policy root must contain policy.py")
    required = [entry]
    ports = root / "ports.json"
    if ports.exists():
        _need(ports.is_file(), "ports.json is not a file")
        required.append(ports)
    revision_file = root / "upstream" / "REVISION"
    if revision_file.exists():
        revision = revision_file.read_text(encoding="utf-8").strip()
        _need(revision == ASPIRE_UPSTREAM_REVISION,
             "ASPIRE upstream REVISION drift")
        required.append(revision_file)
    return {
        "root_name": root.name,
        "entrypoint": "policy.py",
        "required_artifacts": [
            {"path": p.relative_to(root).as_posix(), "bytes": p.stat().st_size,
             "sha256": _sha256_file(p)} for p in required
        ],
        "upstream_revision": ASPIRE_UPSTREAM_REVISION,
    }


def audit_run_bundle(run_root: Path, *, policy_root: Path | None = None,
                     plan_path: Path | None = None,
                     usage_path: Path | None = None,
                     frozen_manifest_path: Path | None = None,
                     run_plan_path: Path | None = None,
                     upstream_revision: str = ASPIRE_UPSTREAM_REVISION) -> dict[str, Any]:
    root = Path(run_root).resolve(strict=True)
    _need(root.is_dir(), f"run root is not a directory: {root}")
    _need(upstream_revision == ASPIRE_UPSTREAM_REVISION,
         "unsupported ASPIRE upstream revision")
    plan = _resolve_artifact(root, plan_path, ("plan.json",), "plan.json")
    usage = _resolve_artifact(root, usage_path, ("model-usage.json",),
                              "model-usage.json")
    frozen = _resolve_artifact(
        root, frozen_manifest_path,
        ("frozen-manifest.sha256", "frozen_manifest.sha256"),
        "frozen skill manifest", allow_external=True,
    )
    plan_value, _ = _read_json(plan)
    usage_value, _ = _read_json(usage)
    plan_summary = _plan_summary(plan_value)
    usage_summary = _usage_summary(usage_value)
    frozen_summary = _frozen_manifest_summary(frozen)
    policy_root_resolved = policy_root.resolve(strict=True) if policy_root is not None else None
    def scope_for(path: Path) -> tuple[str, Path | None]:
        try:
            _relative(path, root)
            return "run", root
        except AuditError:
            pass
        if policy_root_resolved is not None:
            try:
                _relative(path, policy_root_resolved)
                return "policy", policy_root_resolved
            except AuditError:
                pass
        return "external", None

    frozen_scope, frozen_base = scope_for(frozen)
    _need(frozen_scope != "external" or policy_root_resolved is not None,
         "external frozen manifest requires --policy")
    artifacts = [
        _artifact(root, plan, "plan", scope="run", base_root=root),
        _artifact(root, usage, "model_usage", scope="run", base_root=root),
        _artifact(root, frozen, "frozen_manifest", scope=frozen_scope,
                  base_root=frozen_base),
    ]
    run_plan = None
    if run_plan_path is not None:
        run_plan_path = run_plan_path.resolve(strict=True)
        run_plan_value, _ = _read_json(run_plan_path)
        _need(run_plan_value.get("official_cli", "roborsibench") == "roborsibench",
             "run plan is not a RoboRSIBench plan")
        run_plan_scope, run_plan_base = scope_for(run_plan_path)
        run_plan = _artifact(root, run_plan_path, "vla_diag_run_plan",
                             scope=run_plan_scope, base_root=run_plan_base)
        artifacts.append(run_plan)
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "docs_url": DOCS_URL,
        "official_upstream_revision": ASPIRE_UPSTREAM_REVISION,
        "official_policy_format": True,
        "run_root_name": root.name,
        "policy": _policy_summary(policy_root),
        "plan": plan_summary,
        "model_usage": usage_summary,
        "frozen_manifest": frozen_summary,
        "artifacts": artifacts,
        "score_boundary": {
            "official_score_imported": False,
            "official_success_ignored": True,
            "physical_trials": 0,
            "model_scores": 0,
            "native_vla_leaderboard": False,
            "requires_vla_diag_host_trace": True,
            "requires_independent_check_and_replay": True,
        },
    }
    body["receipt_sha256"] = digest(body)
    return body


def validate_receipt(receipt: Mapping[str, Any], *, run_root: Path | None = None,
                     policy_root: Path | None = None) -> None:
    _need(receipt.get("protocol") == PROTOCOL, "wrong bundle receipt protocol")
    recorded = receipt.get("receipt_sha256")
    _need(isinstance(recorded, str) and SHA256.fullmatch(recorded),
         "invalid receipt_sha256")
    body = dict(receipt)
    body.pop("receipt_sha256", None)
    _need(recorded == digest(body), "bundle receipt digest drift")
    _need(receipt.get("official_upstream_revision") == ASPIRE_UPSTREAM_REVISION,
         "ASPIRE upstream revision drift")
    _need(receipt.get("official_policy_format") is True,
         "not an official-format ASPIRE bundle")
    boundary = receipt.get("score_boundary")
    _need(isinstance(boundary, Mapping), "missing score boundary")
    for key in ("official_score_imported", "native_vla_leaderboard"):
        _need(boundary.get(key) is False, f"score boundary violation: {key}")
    _need(boundary.get("physical_trials") == 0 and boundary.get("model_scores") == 0,
         "bundle audit cannot admit a physical score")
    artifacts = receipt.get("artifacts")
    _need(isinstance(artifacts, list) and artifacts, "missing bundle artifacts")
    root = Path(run_root).resolve(strict=True) if run_root is not None else None
    for item in artifacts:
        _need(isinstance(item, Mapping), "invalid artifact record")
        scope = item.get("scope", "run")
        _need(scope in ("run", "policy", "external"), "invalid artifact scope")
        rel = item.get("path")
        _need(isinstance(rel, str) and rel and not Path(rel).is_absolute(),
             "artifact path must be relative")
        _need(isinstance(item.get("sha256"), str) and SHA256.fullmatch(item["sha256"]),
             "invalid artifact sha256")
        base = root if scope == "run" else policy_root if scope == "policy" else None
        if base is not None:
            path = (base / rel).resolve(strict=True)
            _need(_relative(path, base) == Path(rel).as_posix(),
                 "artifact path escapes declared root")
            _need(path.is_file(), f"missing audited artifact: {path}")
            _need(_sha256_file(path) == item["sha256"],
                 f"audited artifact changed: {rel}")


def admission_fragment(receipt: Mapping[str, Any]) -> dict[str, Any]:
    validate_receipt(receipt)
    artifacts = {item["kind"]: item["sha256"] for item in receipt["artifacts"]}
    fragment = {
        "protocol": "vla-diag-rua-aspire-bundle-fragment-v1",
        "bundle_receipt_sha256": receipt["receipt_sha256"],
        "artifacts": artifacts,
        "official_score_imported": False,
        "physical_trials": 0,
        "model_scores": 0,
        "ready_for": ["codex-051-worker-adapter", "codex-036-rua-aspire-interop"],
    }
    fragment["fragment_sha256"] = digest(fragment)
    return fragment


def _load(path: Path) -> dict[str, Any]:
    value, _ = _read_json(path)
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--audit", type=Path, metavar="RUN_ROOT")
    mode.add_argument("--verify", type=Path, metavar="RECEIPT_JSON")
    mode.add_argument("--fragment", type=Path, metavar="RECEIPT_JSON")
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--usage", type=Path)
    parser.add_argument("--frozen-manifest", type=Path)
    parser.add_argument("--run-plan", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.audit:
        receipt = audit_run_bundle(
            args.audit, policy_root=args.policy, plan_path=args.plan,
            usage_path=args.usage, frozen_manifest_path=args.frozen_manifest,
            run_plan_path=args.run_plan,
        )
    else:
        receipt = _load(args.verify or args.fragment)
        validate_receipt(receipt, run_root=args.root, policy_root=args.policy)
        if args.fragment:
            output = admission_fragment(receipt)
            payload = _canonical(output) + b"\n"
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_bytes(payload)
            else:
                print(json.dumps(output, indent=2, sort_keys=True))
            return
    validate_receipt(receipt)
    payload = _canonical(receipt) + b"\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(payload)
    else:
        print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
