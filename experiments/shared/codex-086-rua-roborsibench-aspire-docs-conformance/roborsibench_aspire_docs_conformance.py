"""Score-free conformance gate for the documented RoboRSIBench ASPIRE bundle.

The public ASPIRE integration guide defines a policy tree, an external SAM3 /
Contact-GraspNet service boundary, and a ``plan -> run -> inspect`` lifecycle.
This module turns those documented requirements into a static, hashable gate.
It never imports or executes third-party policy code, starts a service, parses
an official score, or creates a physical trial.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PREFLIGHT_DIR = ROOT / "codex-049-rua-aspire-policy-preflight"
if str(PREFLIGHT_DIR) not in sys.path:
    sys.path.insert(0, str(PREFLIGHT_DIR))
import aspire_policy_preflight as preflight  # noqa: E402

PROTOCOL = "vla-diag-rua-roborsibench-aspire-docs-conformance-v1"
EXPERIMENT = "codex-086-rua-roborsibench-aspire-docs-conformance"
ADAPTER_REVISION = "c086001"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
EXPECTED_UPSTREAM = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
SUPPORTED_PROTOCOLS = ("zero-shot", "direct", "transfer")
PHASES = ("playground", "exam")
SERVICE_PORT_DEFAULTS = {"sam3": 8114, "contact_graspnet": 8115}
REQUIRED_FILES = (
    "policy.py",
    "ports.json",
    "services/bootstrap.sh",
    "services/start.sh",
    "services/check.py",
)
REQUIRED_DIRECTORIES = ("upstream", "aspire_runtime", "prompts", "services")
SCORE_BOUNDARY = {
    "official_score_imported": False,
    "physical_trials": 0,
    "model_scores": 0,
    "native_vla_leaderboard": False,
}


class ConformanceError(ValueError):
    """Raised when the documented ASPIRE bundle contract is violated."""


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ConformanceError(message)


def _inside(root: Path, candidate: Path) -> Path:
    root = root.resolve()
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ConformanceError(f"path escapes policy root: {candidate}") from exc
    return resolved


def _sha256_file(path: Path) -> str:
    hasher = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _path_info(root: Path, relative: str, *, kind: str) -> dict[str, Any]:
    path = _inside(root, root / relative)
    exists = path.is_file() if kind == "file" else path.is_dir()
    item: dict[str, Any] = {
        "path": relative,
        "kind": kind,
        "exists": exists,
        "symlink": path.is_symlink(),
    }
    if exists and kind == "file":
        item.update({"bytes": path.stat().st_size, "sha256": _sha256_file(path)})
    return item


def _bundle_manifest(root: Path) -> list[dict[str, Any]]:
    paths: list[Path] = []
    for relative in REQUIRED_FILES:
        path = _inside(root, root / relative)
        if path.is_file():
            paths.append(path)
    for relative in REQUIRED_DIRECTORIES:
        directory = _inside(root, root / relative)
        if directory.is_dir():
            paths.extend(
                path for path in sorted(directory.rglob("*"))
                if path.is_file() and "__pycache__" not in path.parts
            )
    entries: list[dict[str, Any]] = []
    for path in sorted({p.resolve() for p in paths}, key=lambda p: p.as_posix()):
        entries.append({
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
        })
    return entries


def _ports_summary(root: Path, errors: list[str]) -> dict[str, Any]:
    path = _inside(root, root / "ports.json")
    if not path.is_file():
        return {"path": "ports.json", "exists": False, "ports": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        errors.append(f"ports.json cannot be read: {exc}")
        return {"path": "ports.json", "exists": True, "parse": "failed", "ports": {}}
    ports: dict[str, int | None] = {}
    for key in SERVICE_PORT_DEFAULTS:
        value = data.get(key) if isinstance(data, dict) else None
        if isinstance(value, dict):
            value = value.get("port")
        if type(value) is not int or not 1 <= value <= 65535:
            errors.append(f"ports.json has invalid {key} port")
            ports[key] = None
        else:
            ports[key] = value
    values = [value for value in ports.values() if value is not None]
    if len(values) == len(ports) and len(set(values)) != len(values):
        errors.append("SAM3 and Contact-GraspNet ports must be distinct")
    return {
        "path": "ports.json",
        "exists": True,
        "parse": "ok",
        "ports": ports,
        "default_ports": dict(SERVICE_PORT_DEFAULTS),
        "uses_documented_defaults": ports == SERVICE_PORT_DEFAULTS,
        "shared_by_policy_and_services": True,
    }


def inspect_bundle(
    policy_root: str | Path,
    *,
    expected_upstream: str = EXPECTED_UPSTREAM,
) -> dict[str, Any]:
    """Inspect a policy bundle without importing or executing third-party code."""
    root = Path(policy_root).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    if not root.is_dir():
        errors.append("policy root is not a directory")
        preflight_receipt: dict[str, Any] = {
            "status": "rejected",
            "errors": ["policy root is not a directory"],
        }
    else:
        preflight_receipt = preflight.inspect_policy_root(
            root, expected_upstream=expected_upstream,
        )
        errors.extend(str(item) for item in preflight_receipt.get("errors", []))
        warnings.extend(str(item) for item in preflight_receipt.get("warnings", []))

    layout: dict[str, Any] = {}
    if root.is_dir():
        for relative in REQUIRED_FILES:
            layout[relative] = _path_info(root, relative, kind="file")
        for relative in REQUIRED_DIRECTORIES:
            layout[relative] = _path_info(root, relative, kind="directory")
        for relative, info in layout.items():
            if not info["exists"]:
                errors.append(f"missing documented ASPIRE path: {relative}")
            if info["symlink"]:
                errors.append(f"symlink is not admitted in policy bundle: {relative}")
    ports = _ports_summary(root, errors) if root.is_dir() else {}

    bundle_manifest = _bundle_manifest(root) if root.is_dir() else []
    manifest_body = {
        "official_upstream_commit": expected_upstream,
        "observed_upstream_commit": preflight_receipt.get("official_upstream", {}).get("observed_commit"),
        "files": bundle_manifest,
    }
    manifest_body["manifest_sha256"] = digest(manifest_body)
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "adapter_revision": ADAPTER_REVISION,
        "documentation": DOC_URL,
        "policy_root": str(root),
        "official_upstream": preflight_receipt.get("official_upstream", {}),
        "preflight": {
            "protocol": preflight_receipt.get("protocol"),
            "status": preflight_receipt.get("status"),
            "receipt_sha256": preflight_receipt.get("receipt_sha256"),
            "entrypoint": preflight_receipt.get("entrypoint", {}),
        },
        "layout": layout,
        "ports": ports,
        "service_boundary": {
            "services": ["sam3", "contact_graspnet"],
            "service_scripts": [
                "services/bootstrap.sh", "services/start.sh", "services/check.py",
            ],
            "started_by": "operator_host",
            "evaluator_starts_services": False,
            "health_receipt_required_before_physical_run": True,
        },
        "lifecycle": {
            "commands": ["plan", "run", "inspect"],
            "official_report_artifact": "report.json",
            "playground_score_eligible": False,
            "exam_score_eligible_in_vla_diag": False,
            "note": "Exam is only an execution phase; VLA-Diag still owns final labels.",
        },
        "bundle_manifest": manifest_body,
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
        "status": "passed" if not errors else "rejected",
        "errors": errors,
        "warnings": warnings,
    }
    body["receipt_sha256"] = digest(body)
    return body


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "docs conformance protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "docs conformance experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    observed = receipt.get("receipt_sha256")
    _need(isinstance(observed, str), "receipt_sha256 missing")
    expected = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    _need(observed == expected, "docs conformance receipt digest drift")
    _need(receipt.get("status") in {"passed", "rejected"}, "invalid docs conformance status")
    return True


def _validate_run_args(
    *, protocol: str, phase: str, scene: str, target: str,
    policy_root: Path, output_root: Path,
) -> None:
    _need(protocol in SUPPORTED_PROTOCOLS, f"unsupported protocol: {protocol}")
    _need(phase in PHASES, f"unsupported phase: {phase}")
    _need(bool(scene.strip()), "scene must be non-empty")
    _need(bool(target.strip()), "target must be non-empty")
    _need(policy_root.is_dir(), "policy_root must be an existing directory")
    _need(output_root.resolve() != policy_root.resolve(), "output must differ from policy root")
    _need(not output_root.resolve().is_relative_to(policy_root.resolve()),
          "output root must be outside policy root")


def build_lifecycle_commands(
    *, protocol: str, phase: str, scene: str, target: str,
    policy_root: str | Path, output_root: str | Path,
    executable: str = "roborsibench", runtime_launcher: str | Path | None = None,
) -> dict[str, list[str]]:
    """Build shell-free commands matching the ASPIRE guide's CLI lifecycle."""
    policy = Path(policy_root).expanduser().resolve()
    output = Path(output_root).expanduser().resolve()
    _validate_run_args(
        protocol=protocol, phase=phase, scene=scene, target=target,
        policy_root=policy, output_root=output,
    )
    plan = [
        executable, "plan", "--protocol", protocol,
        "--scene", scene, "--target", target,
    ]
    run = [
        executable, "run", "--protocol", protocol,
        "--scene", scene, "--target", target,
        "--policy", str(policy), "--output", str(output),
    ]
    if runtime_launcher is not None:
        run[run.index("--output"):run.index("--output")] = [
            "--runtime-launcher", str(Path(runtime_launcher).expanduser().resolve()),
        ]
    inspect_target = output / protocol / scene
    inspect = [executable, "inspect", str(inspect_target)]
    return {"plan": plan, "run": run, "inspect": inspect, "phase": [phase]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-root", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-upstream", default=EXPECTED_UPSTREAM)
    parser.add_argument("--protocol", choices=SUPPORTED_PROTOCOLS)
    parser.add_argument("--phase", choices=PHASES)
    parser.add_argument("--scene")
    parser.add_argument("--target")
    parser.add_argument("--run-output", type=Path)
    parser.add_argument("--runtime-launcher", type=Path)
    args = parser.parse_args(argv)
    receipt = inspect_bundle(args.policy_root, expected_upstream=args.expected_upstream)
    if all(value is not None for value in (args.protocol, args.phase, args.scene, args.target, args.run_output)):
        try:
            receipt["lifecycle_commands"] = build_lifecycle_commands(
                protocol=args.protocol, phase=args.phase, scene=args.scene,
                target=args.target, policy_root=args.policy_root,
                output_root=args.run_output, runtime_launcher=args.runtime_launcher,
            )
        except ConformanceError as exc:
            receipt["errors"] = [*receipt["errors"], str(exc)]
            receipt["status"] = "rejected"
        receipt["receipt_sha256"] = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    validate_receipt(receipt)
    payload = json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.output:
        out = args.output.expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0 if receipt["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
