"""Fail-closed static preflight for a RoboRSIBench ASPIRE policy tree.

This is deliberately a *preflight* and not a policy runner.  It never imports
or executes third-party policy code, never starts SAM3/Contact-GraspNet, and
never creates a physical trial.  Its job is to prove that the policy directory
is the one described by the RoboRSIBench ASPIRE adapter before a later real
Worker↔VLA-Diag IPC run is allowed to start.
"""
from __future__ import annotations

import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping


PROTOCOL = "vla-diag-rua-roborsibench-aspire-preflight-v1"
ADAPTER_REVISION = "c049000"
OFFICIAL_UPSTREAM_COMMIT = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
SERVICE_KEYS = ("sam3", "contact_graspnet")

SCORE_BOUNDARY = {
    "official_aspire_score_claimed": False,
    "native_vla_leaderboard": False,
    "physical_trials": 0,
    "model_scores": 0,
}


class PreflightError(ValueError):
    """Raised for an invalid preflight input."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _inside(root: Path, candidate: Path) -> Path:
    root = root.resolve()
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PreflightError(f"path escapes policy root: {candidate}") from exc
    return resolved


def _sha256_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_revision(upstream: Path) -> tuple[str | None, str | None]:
    """Return (revision, error) without mutating the upstream checkout."""
    try:
        result = subprocess.run(
            ["git", "-C", str(upstream), "rev-parse", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"unable to inspect upstream git checkout: {exc}"
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        return None, f"upstream git rev-parse failed: {detail}"
    revision = result.stdout.strip()
    if len(revision) != 40 or any(c not in "0123456789abcdef" for c in revision.lower()):
        return None, "upstream git returned a non-SHA1 revision"
    return revision, None


def _base_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ast.unparse(node)


def _inspect_entrypoint(root: Path, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    path = _inside(root, root / "policy.py")
    if not path.is_file():
        errors.append("missing policy.py")
        return {"path": "policy.py", "exists": False}
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        errors.append(f"policy.py cannot be parsed: {exc}")
        return {"path": "policy.py", "exists": True, "parse": "failed"}

    policy_nodes = [
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Policy"
    ]
    if not policy_nodes:
        errors.append("policy.py does not define class Policy")
        bases: list[str] = []
        has_interact = False
    else:
        policy_node = policy_nodes[0]
        bases = [_base_name(base) for base in policy_node.bases]
        if "BasePolicy" not in bases:
            errors.append("Policy is not declared as a BasePolicy subclass")
        has_interact = any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "interact"
            for node in policy_node.body
        )
        if not has_interact:
            warnings.append("Policy has no local interact() method; verify inherited behavior before IPC")

    return {
        "path": "policy.py",
        "exists": True,
        "parse": "ok",
        "sha256": _sha256_file(path),
        "policy_class": bool(policy_nodes),
        "base_classes": bases,
        "has_interact": has_interact,
        "imported": False,
        "executed": False,
    }


def _inspect_ports(root: Path, errors: list[str]) -> dict[str, Any]:
    path = _inside(root, root / "ports.json")
    if not path.is_file():
        errors.append("missing ports.json")
        return {"path": "ports.json", "exists": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        errors.append(f"ports.json cannot be read: {exc}")
        return {"path": "ports.json", "exists": True, "parse": "failed"}
    if not isinstance(data, dict):
        errors.append("ports.json must contain an object")
        return {"path": "ports.json", "exists": True, "parse": "failed"}

    ports: dict[str, int | None] = {}
    for key in SERVICE_KEYS:
        value = data.get(key)
        if isinstance(value, dict):
            value = value.get("port")
        if type(value) is not int or not (1 <= value <= 65535):
            errors.append(f"ports.json has invalid {key} port")
            ports[key] = None
        else:
            ports[key] = value
    if all(value is not None for value in ports.values()) and len(set(ports.values())) != len(ports):
        errors.append("SAM3 and Contact-GraspNet ports must be distinct")

    return {
        "path": "ports.json",
        "exists": True,
        "parse": "ok",
        "sha256": _sha256_file(path),
        "ports": ports,
        "health_check_performed": False,
    }


def _layout(root: Path, errors: list[str]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for relative, kind in (
        ("policy.py", "file"),
        ("upstream", "directory"),
        ("aspire_runtime", "directory"),
        ("prompts", "directory"),
        ("ports.json", "file"),
    ):
        path = _inside(root, root / relative)
        exists = path.is_file() if kind == "file" else path.is_dir()
        result[relative] = {"kind": kind, "exists": exists}
        if not exists:
            errors.append(f"missing required {kind}: {relative}")
    return result


def _tracked_files(root: Path) -> list[dict[str, Any]]:
    """Hash only adapter-owned source/config, not model weights or services."""
    paths: list[Path] = []
    for relative in ("policy.py", "ports.json"):
        path = _inside(root, root / relative)
        if path.is_file():
            paths.append(path)
    for relative in ("aspire_runtime", "prompts"):
        directory = _inside(root, root / relative)
        if directory.is_dir():
            paths.extend(
                path for path in sorted(directory.rglob("*"))
                if path.is_file() and "__pycache__" not in path.parts
            )
    entries = []
    for path in sorted(paths):
        entries.append({
            "path": path.relative_to(root).as_posix(),
            "sha256": _sha256_file(path),
            "bytes": path.stat().st_size,
        })
    return entries


def inspect_policy_root(
    policy_root: str | Path,
    *,
    expected_upstream: str = OFFICIAL_UPSTREAM_COMMIT,
) -> dict[str, Any]:
    """Inspect a policy directory and return a signed, score-free receipt."""
    root = Path(policy_root).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    if not root.is_dir():
        errors.append("policy root is not a directory")

    layout = _layout(root, errors) if root.is_dir() else {}
    entrypoint = _inspect_entrypoint(root, errors, warnings) if root.is_dir() else {}
    ports = _inspect_ports(root, errors) if root.is_dir() else {}

    upstream_path = _inside(root, root / "upstream") if root.is_dir() else root
    observed_upstream: str | None = None
    upstream_error: str | None = None
    if upstream_path.is_dir():
        observed_upstream, upstream_error = _git_revision(upstream_path)
        if upstream_error:
            errors.append(upstream_error)
    else:
        errors.append("upstream checkout is unavailable")
    upstream_match = observed_upstream == expected_upstream
    if not upstream_match:
        errors.append(
            f"upstream revision mismatch: expected {expected_upstream}, observed {observed_upstream}"
        )

    files = _tracked_files(root) if root.is_dir() else []
    manifest = {
        "adapter_revision": ADAPTER_REVISION,
        "official_upstream_commit": expected_upstream,
        "observed_upstream_commit": observed_upstream,
        "files": files,
    }
    manifest["manifest_sha256"] = digest(manifest)

    receipt: dict[str, Any] = {
        "protocol": PROTOCOL,
        "adapter_revision": ADAPTER_REVISION,
        "documentation": DOC_URL,
        "policy_root": str(root),
        "official_upstream": {
            "repository": "NVlabs/ASPIRE",
            "expected_commit": expected_upstream,
            "observed_commit": observed_upstream,
            "match": upstream_match,
            "error": upstream_error,
        },
        "layout": layout,
        "entrypoint": entrypoint,
        "ports": ports,
        "manifest": manifest,
        "service_health": {
            "required": True,
            "health_check_performed": False,
            "status": "not_run",
            "note": "SAM3 and Contact-GraspNet must be checked manually before physical IPC",
        },
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "status": "passed" if not errors else "rejected",
        "errors": errors,
        "warnings": warnings,
    }
    receipt["receipt_sha256"] = digest(receipt)
    return receipt


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    if not isinstance(receipt, Mapping):
        raise PreflightError("receipt must be a mapping")
    required = {
        "protocol", "adapter_revision", "documentation", "policy_root",
        "official_upstream", "layout", "entrypoint", "ports", "manifest",
        "service_health", "score_boundary", "sealed_holdout_touched", "status",
        "errors", "warnings", "receipt_sha256",
    }
    if set(receipt) != required:
        raise PreflightError("receipt fields drift")
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    if receipt["receipt_sha256"] != digest(body):
        raise PreflightError("receipt digest drift")
    if receipt["protocol"] != PROTOCOL:
        raise PreflightError("protocol drift")
    if receipt["score_boundary"] != SCORE_BOUNDARY:
        raise PreflightError("score boundary drift")
    if receipt["sealed_holdout_touched"] is not False:
        raise PreflightError("sealed holdout flag must remain false")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-root", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--expected-upstream",
        default=OFFICIAL_UPSTREAM_COMMIT,
        help="40-character ASPIRE upstream commit to require",
    )
    args = parser.parse_args(argv)
    receipt = inspect_policy_root(
        args.policy_root,
        expected_upstream=args.expected_upstream,
    )
    validate_receipt(receipt)
    payload = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(payload, encoding="utf-8")
    sys.stdout.write(payload)
    return 0 if receipt["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
