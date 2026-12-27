"""Score-free RoboRSIBench/ASPIRE CLI bridge for VLA-Diag RUA runs.

The RoboRSIBench documentation exposes a useful, reproducible outer protocol:
``plan -> run -> inspect`` with Zero-shot/Direct/Transfer scheduling, a Policy directory,
and a run output tree.  This adapter uses that protocol as an *execution
boundary* only.  It never imports an official RoboRSIBench/ASPIRE score and it
does not replace the VLA-Diag physical checker, strict/strict20/relaxed/weak
scoring, or CPU/no-render replay.

The adapter is intentionally useful before the third-party checkout is
available: command construction, provenance, sealed-task checks, and artifact
inventory are all deterministic and tested without a GPU or a subprocess.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PREFLIGHT_DIR = ROOT / "codex-049-rua-aspire-policy-preflight"
if str(PREFLIGHT_DIR) not in sys.path:
    sys.path.insert(0, str(PREFLIGHT_DIR))
import aspire_policy_preflight as preflight  # noqa: E402

PROTOCOL = "vla-diag-rua-roborsibench-aspire-cli-adapter-v1"
EXPERIMENT = "codex-073-rua-roborsibench-aspire-cli-adapter"
ADAPTER_REVISION = "c073001"
DOC_URL = "https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/"
EXPECTED_UPSTREAM = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
SUPPORTED_PROTOCOLS = ("zero-shot", "direct", "transfer")
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}

# These names are stable in the public RoboRSIBench/ASPIRE evidence contract.
# We only hash/inventory them; we never parse success/reward/score fields.
ARTIFACT_NAMES = {
    # RoboRSIBench documents plan.json + report.json as the canonical per-run
    # evidence.  The older aliases remain accepted for compatibility with
    # prior local smoke outputs, but are never parsed for score fields.
    "plan": ("plan.json",),
    "report": ("report.json",),
    "model_usage": ("model-usage.json", "model_usage.json"),
    "frozen_manifest": ("frozen-manifest.sha256",),
    "run_trace": ("run.json", "receipt.json", "events.json", "trace.json"),
}


class CliAdapterError(ValueError):
    """Raised for an invalid or unsafe CLI adapter request."""


@dataclass(frozen=True)
class RunSpec:
    """A single scheduled RoboRSIBench protocol invocation.

    ``protocol`` is the RoboRSIBench schedule (Zero-shot, Direct, or Transfer), not a
    VLA-Diag score.  RoboRSIBench may schedule Playground and Exam nodes under
    that protocol; the output tree remains the source of truth for later
    phase-specific evidence gating.
    """

    protocol: str
    scene: str
    target: str
    policy_root: Path
    output_root: Path
    executable: str = "roborsibench"
    runtime_launcher: Path | None = None
    cwd: Path | None = None
    task_suite: str | None = None
    task_id: int | None = None
    extra_args: tuple[str, ...] = ()

    def normalized(self) -> "RunSpec":
        policy_root = self.policy_root.expanduser().resolve()
        output_root = self.output_root.expanduser().resolve()
        runtime_launcher = (
            self.runtime_launcher.expanduser().resolve()
            if self.runtime_launcher is not None else None
        )
        cwd = self.cwd.expanduser().resolve() if self.cwd is not None else None
        return RunSpec(
            protocol=self.protocol,
            scene=self.scene,
            target=self.target,
            policy_root=policy_root,
            output_root=output_root,
            executable=self.executable,
            runtime_launcher=runtime_launcher,
            cwd=cwd,
            task_suite=self.task_suite,
            task_id=self.task_id,
            extra_args=tuple(self.extra_args),
        )


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, allow_nan=False, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value)
    return sha256(raw).hexdigest()


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CliAdapterError(message)


def _inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def validate_spec(spec: RunSpec, *, require_fresh_output: bool = False) -> RunSpec:
    """Validate a request without touching a simulator or third-party code."""
    spec = spec.normalized()
    _need(spec.protocol in SUPPORTED_PROTOCOLS,
          f"protocol must be one of {SUPPORTED_PROTOCOLS}")
    _need(bool(spec.scene.strip()), "scene must be non-empty")
    _need(bool(spec.target.strip()), "target must be non-empty")
    _need(bool(spec.executable.strip()), "executable must be non-empty")
    _need(spec.policy_root.is_dir(), "policy_root must be an existing directory")
    _need(spec.output_root != spec.policy_root,
          "output_root must be separate from policy_root")
    _need(not _inside(spec.policy_root, spec.output_root),
          "output_root must not be inside policy_root")
    if spec.runtime_launcher is not None:
        _need(spec.runtime_launcher.is_file(), "runtime_launcher must be an existing file")
    if spec.task_suite == "libero_object" and spec.task_id in SEALED_LIBERO_OBJECT_TASKS:
        raise CliAdapterError(
            "sealed libero_object task 7-9 is permanently forbidden; no CLI was started"
        )
    for arg in spec.extra_args:
        _need(isinstance(arg, str) and arg, "extra_args must contain non-empty strings")
    if require_fresh_output and spec.output_root.exists():
        children = tuple(spec.output_root.iterdir()) if spec.output_root.is_dir() else (spec.output_root,)
        _need(not children, "output_root must be absent or empty for a fresh run")
    return spec


def build_plan_command(spec: RunSpec) -> list[str]:
    """Build the documented ``roborsibench plan`` command."""
    spec = validate_spec(spec)
    return [
        spec.executable, "plan",
        "--protocol", spec.protocol,
        "--scene", spec.scene,
        "--target", spec.target,
    ] + list(spec.extra_args)


def build_run_command(spec: RunSpec) -> list[str]:
    """Build the documented ``roborsibench run`` command."""
    spec = validate_spec(spec)
    command = [
        spec.executable, "run",
        "--protocol", spec.protocol,
        "--scene", spec.scene,
        "--target", spec.target,
        "--policy", str(spec.policy_root),
    ]
    if spec.runtime_launcher is not None:
        command += ["--runtime-launcher", str(spec.runtime_launcher)]
    command += ["--output", str(spec.output_root)]
    command += list(spec.extra_args)
    return command


def _inspect_target(spec: RunSpec) -> Path:
    """Choose the most specific documented output directory for ``inspect``."""
    candidates = (
        spec.output_root / spec.protocol / spec.scene,
        spec.output_root / spec.protocol,
        spec.output_root,
    )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return spec.output_root


def build_inspect_command(spec: RunSpec, *, inspect_target: Path | None = None) -> list[str]:
    spec = validate_spec(spec)
    target = inspect_target.expanduser().resolve() if inspect_target else _inspect_target(spec)
    _need(target == spec.output_root or _inside(spec.output_root, target),
          "inspect target must be inside output_root")
    return [spec.executable, "inspect", str(target)]


def _sha256_file(path: Path) -> str:
    hasher = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _find_named(root: Path, names: Sequence[str]) -> dict[str, Any]:
    matches: list[Path] = []
    if root.is_dir():
        for name in names:
            matches.extend(path for path in root.rglob(name) if path.is_file())
    unique = sorted({path.resolve() for path in matches}, key=lambda path: path.as_posix())
    if len(unique) != 1:
        return {
            "status": "missing" if not unique else "ambiguous",
            "paths": [str(path.relative_to(root)) for path in unique],
        }
    path = unique[0]
    return {
        "status": "found",
        "path": str(path.relative_to(root)),
        "bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
    }


def inventory_artifacts(output_root: Path) -> dict[str, Any]:
    """Inventory evidence paths without reading their JSON semantics."""
    root = output_root.expanduser().resolve()
    artifacts = {
        key: _find_named(root, names) for key, names in ARTIFACT_NAMES.items()
    }
    # The documented lifecycle emits plan.json and report.json.  Keep the
    # legacy model-usage fallback so previously archived score-free fixtures
    # remain inspectable; Codex 082 applies the stricter phase-aware gate.
    ready = (
        artifacts["plan"]["status"] == "found"
        and (
            artifacts["report"]["status"] == "found"
            or artifacts["model_usage"]["status"] == "found"
        )
    )
    return {
        "root": str(root),
        "artifacts": artifacts,
        "ready_for_evidence_gate": ready,
        "score_fields_parsed": False,
    }


def _preflight_summary(receipt: Mapping[str, Any] | None,
                       policy_root: Path) -> dict[str, Any]:
    if receipt is None:
        return {
            "status": "not_supplied",
            "policy_root": str(policy_root),
            "verified": False,
        }
    try:
        preflight.validate_receipt(receipt)
    except Exception as exc:  # noqa: BLE001 - receipt is an external boundary
        return {
            "status": "rejected",
            "policy_root": str(policy_root),
            "verified": False,
            "error": str(exc),
        }
    observed_root = Path(str(receipt.get("policy_root", ""))).expanduser().resolve()
    official = receipt.get("official_upstream")
    observed_commit = official.get("observed_commit") if isinstance(official, Mapping) else None
    verified = (
        receipt.get("status") == "passed"
        and receipt.get("sealed_holdout_touched") is False
        and observed_root == policy_root
        and observed_commit == EXPECTED_UPSTREAM
        and receipt.get("score_boundary") == preflight.SCORE_BOUNDARY
    )
    return {
        "status": "passed" if verified else "rejected",
        "policy_root": str(policy_root),
        "verified": verified,
        "receipt_sha256": receipt.get("receipt_sha256"),
        "official_upstream_commit": observed_commit,
        "sealed_holdout_touched": receipt.get("sealed_holdout_touched"),
    }


def _capture_process(command: Sequence[str], *, cwd: Path | None,
                     env: Mapping[str, str] | None, timeout_s: float) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            list(command), cwd=str(cwd) if cwd else None,
            env=dict(env) if env is not None else None,
            capture_output=True, check=False, timeout=timeout_s,
            shell=False,
        )
        status = "completed"
        returncode: int | None = completed.returncode
        error: str | None = None
        stdout = completed.stdout or b""
        stderr = completed.stderr or b""
    except subprocess.TimeoutExpired as exc:
        status = "timeout"
        returncode = None
        error = f"timeout after {timeout_s}s"
        stdout = exc.stdout or b""
        stderr = exc.stderr or b""
    except OSError as exc:
        status = "spawn_error"
        returncode = None
        error = str(exc)
        stdout = b""
        stderr = b""
    elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
    return {
        "status": status,
        "returncode": returncode,
        "duration_ms": elapsed_ms,
        "stdout_bytes": len(stdout),
        "stderr_bytes": len(stderr),
        "stdout_sha256": digest(stdout),
        "stderr_sha256": digest(stderr),
        "error": error,
    }


def _write_receipt(path: Path, receipt: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def run_adapter(spec: RunSpec, *, preflight_receipt: Mapping[str, Any] | None = None,
                timeout_s: float = 3600.0, dry_run: bool = False,
                env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Run plan/run/inspect or produce a deterministic score-free dry run."""
    spec = validate_spec(spec, require_fresh_output=not dry_run)
    preflight_info = _preflight_summary(preflight_receipt, spec.policy_root)
    commands = {
        "plan": build_plan_command(spec),
        "run": build_run_command(spec),
        "inspect": build_inspect_command(spec),
    }
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "adapter_revision": ADAPTER_REVISION,
        "documentation": DOC_URL,
        "request": {
            "protocol": spec.protocol,
            "scene": spec.scene,
            "target": spec.target,
            "policy_root": str(spec.policy_root),
            "output_root": str(spec.output_root),
            "task_suite": spec.task_suite,
            "task_id": spec.task_id,
            "schedule_scope": "roborsibench_protocol_schedule",
        },
        "commands": commands,
        "preflight": preflight_info,
        "execution": {},
        "artifacts": inventory_artifacts(spec.output_root),
        "score_boundary": dict(SCORE_BOUNDARY),
        "sealed_holdout_touched": False,
    }
    if dry_run:
        body["status"] = "planned_only"
        body["execution"] = {"started": False, "reason": "dry_run"}
    elif not preflight_info["verified"]:
        body["status"] = "blocked_preflight"
        body["execution"] = {"started": False, "reason": "preflight_not_verified"}
    else:
        spec.output_root.mkdir(parents=True, exist_ok=True)
        process: dict[str, Any] = {}
        process["plan"] = _capture_process(
            commands["plan"], cwd=spec.cwd, env=env, timeout_s=timeout_s,
        )
        if process["plan"]["status"] == "completed" and process["plan"]["returncode"] == 0:
            process["run"] = _capture_process(
                commands["run"], cwd=spec.cwd, env=env, timeout_s=timeout_s,
            )
        else:
            process["run"] = {"status": "skipped", "reason": "plan_failed"}
        if process["run"].get("status") == "completed" and process["run"].get("returncode") == 0:
            process["inspect"] = _capture_process(
                commands["inspect"], cwd=spec.cwd, env=env, timeout_s=timeout_s,
            )
        else:
            process["inspect"] = {"status": "skipped", "reason": "run_failed"}
        body["execution"] = process
        body["artifacts"] = inventory_artifacts(spec.output_root)
        run_ok = process["run"].get("status") == "completed" and process["run"].get("returncode") == 0
        if run_ok and body["artifacts"]["ready_for_evidence_gate"]:
            body["status"] = "ready_for_evidence_gate"
        elif run_ok:
            body["status"] = "needs_artifact_mapping"
        else:
            body["status"] = "rejected"
    body["receipt_sha256"] = digest(body)
    return body


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "experiment drift")
    _need(receipt.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    expected = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    _need(receipt.get("receipt_sha256") == expected, "receipt digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", choices=SUPPORTED_PROTOCOLS, required=True)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--policy-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--preflight-receipt", type=Path)
    parser.add_argument("--runtime-launcher", type=Path)
    parser.add_argument("--binary", default="roborsibench")
    parser.add_argument("--cwd", type=Path)
    parser.add_argument("--task-suite")
    parser.add_argument("--task-id", type=int)
    parser.add_argument("--extra-arg", action="append", default=[])
    parser.add_argument("--timeout-s", type=float, default=3600.0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    receipt_input: Mapping[str, Any] | None = None
    if args.preflight_receipt is not None:
        receipt_input = json.loads(args.preflight_receipt.read_text(encoding="utf-8-sig"))
    spec = RunSpec(
        protocol=args.protocol, scene=args.scene, target=args.target,
        policy_root=args.policy_root, output_root=args.output_root,
        executable=args.binary, runtime_launcher=args.runtime_launcher,
        cwd=args.cwd, task_suite=args.task_suite, task_id=args.task_id,
        extra_args=tuple(args.extra_arg),
    )
    try:
        receipt = run_adapter(
            spec, preflight_receipt=receipt_input, timeout_s=args.timeout_s,
            dry_run=args.dry_run,
        )
    except (CliAdapterError, OSError, json.JSONDecodeError) as exc:
        print(f"codex-073 adapter rejected request: {exc}", file=sys.stderr)
        return 2
    _write_receipt(args.out, receipt)
    print(json.dumps({
        "status": receipt["status"],
        "protocol": args.protocol,
        "scene": args.scene,
        "target": args.target,
        "official_score_imported": receipt["score_boundary"]["official_score_imported"],
        "ready_for_evidence_gate": receipt["artifacts"]["ready_for_evidence_gate"],
        "receipt_sha256": receipt["receipt_sha256"],
    }, sort_keys=True))
    return 0 if receipt["status"] in {"planned_only", "ready_for_evidence_gate"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
