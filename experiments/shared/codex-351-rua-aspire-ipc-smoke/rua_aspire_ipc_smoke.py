"""Score-free subprocess IPC smoke for an ASPIRE-shaped Policy(BasePolicy).

The smoke is deliberately one layer above the official RoboRSIBench runtime:
it starts a real external Python worker, sends only the host-authorized task
and observation packet, validates continuous actions and request lineage, and
persists a zero-score receipt. It does not run a simulator, model checkpoint,
third-party service, or official scorer.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
PROFILE_DIR = HERE.parent / "codex-350-rua-open-hybrid-fairness"
if str(PROFILE_DIR) not in sys.path:
    sys.path.insert(0, str(PROFILE_DIR))
from open_hybrid_profile import ContractError, digest, normalize_action  # noqa: E402

PROTOCOL = "vla-diag-rua-aspire-ipc-smoke-v1"
WORKER_BASE_CLASS = "Policy(BasePolicy)"
OBSERVATION_KEYS = ("front_rgb", "wrist_rgb", "proprio")
ACTION_SCHEMA = {
    "representation": "continuous_vector",
    "dtype": "float32",
    "dimension": 3,
    "low": [-1.0, -1.0, -1.0],
    "high": [1.0, 1.0, 1.0],
    "frame": "eef_local_gripper",
}
FORBIDDEN_HOST_FIELDS = frozenset({
    "evaluator_state", "success_predicate", "official_score", "privileged_state",
})


class IPCError(RuntimeError):
    """Raised for a protocol, process, or score-boundary violation."""


def _line(value: Mapping[str, Any]) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":"))


def _parse_lines(stdout: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, raw in enumerate(stdout.splitlines()):
        if not raw.strip():
            raise IPCError(f"blank worker output at line {index}")
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise IPCError(f"non-json worker output at line {index}") from exc
        if not isinstance(value, dict):
            raise IPCError(f"worker output is not an object at line {index}")
        rows.append(value)
    return rows


def _frame(tick: int) -> dict[str, Any]:
    snapshot = f"snapshot-{tick:03d}"
    return {
        "type": "observe",
        "protocol": PROTOCOL,
        "request_id": f"smoke-{tick:03d}",
        "tick": tick,
        "task": {
            "suite": "libero_goal", "task_id": 2, "seed_index": 3,
            "init_state_id": 5,
        },
        "observation": {
            "keys": list(OBSERVATION_KEYS),
            "front_rgb": f"front-{tick}",
            "wrist_rgb": f"wrist-{tick}",
            "proprio": [0.0, 0.0, 0.0],
            "capture_count": 1,
            "fresh": True,
            "frame_index": tick,
            "snapshot_id": snapshot,
            "instance_id": "smoke-instance-0",
            "source_stamp": {"instance_id": "smoke-instance-0", "tick": tick},
            "brain_snapshot_id": snapshot,
            "cerebellum_snapshot_id": snapshot,
        },
        "allowed_observation_keys": list(OBSERVATION_KEYS),
        "action_schema": ACTION_SCHEMA,
        "track": "hybrid_reclaim",
        "block_ticks": 1,
    }


def _contains_forbidden(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(key in FORBIDDEN_HOST_FIELDS or _contains_forbidden(child)
                   for key, child in value.items())
    if isinstance(value, (list, tuple)):
        return any(_contains_forbidden(child) for child in value)
    return False


def build_messages(frames: int) -> list[dict[str, Any]]:
    if type(frames) is not int or not 1 <= frames <= 20:
        raise IPCError("invalid frame count")
    messages: list[dict[str, Any]] = [{"type": "start", "protocol": PROTOCOL}]
    messages.extend(_frame(tick) for tick in range(frames))
    messages.append({"type": "finish", "protocol": PROTOCOL})
    if any(_contains_forbidden(message) for message in messages):
        raise IPCError("host payload contains evaluator state")
    return messages


def _validate_hello(row: Mapping[str, Any]) -> None:
    required = {"type", "protocol", "base_class", "entrypoint", "policy_revision",
                "continuous_action", "score_claims"}
    if set(row) != required:
        raise IPCError("worker hello fields drift")
    if row["type"] != "hello" or row["protocol"] != PROTOCOL:
        raise IPCError("worker hello protocol drift")
    if row["base_class"] != WORKER_BASE_CLASS or row["entrypoint"] != "policy.py":
        raise IPCError("worker is not an ASPIRE-shaped Policy(BasePolicy)")
    if row["continuous_action"] is not True or row["score_claims"] is not False:
        raise IPCError("worker hello violates score-free contract")


def _validate_action(row: Mapping[str, Any], request: Mapping[str, Any]) -> dict[str, Any]:
    required = {"type", "protocol", "request_id", "action", "mode", "action_digest",
                "declaration"}
    if set(row) != required:
        raise IPCError("worker action fields drift")
    if row["type"] != "act" or row["protocol"] != PROTOCOL:
        raise IPCError("worker action protocol drift")
    if row["request_id"] != request["request_id"]:
        raise IPCError("request id mismatch")
    try:
        action = normalize_action(row["action"], ACTION_SCHEMA)
    except ContractError as exc:
        raise IPCError(str(exc)) from exc
    if row["action_digest"] != digest(list(action)):
        raise IPCError("action digest mismatch")
    if row["mode"] not in {"direct", "delegated", "hybrid"}:
        raise IPCError("invalid worker mode")
    if not isinstance(row["declaration"], str) or not row["declaration"]:
        raise IPCError("missing worker declaration")
    if any(field in row for field in FORBIDDEN_HOST_FIELDS):
        raise IPCError("worker leaked evaluator field")
    return {"request_id": row["request_id"], "mode": row["mode"],
            "action_digest": row["action_digest"]}


def _validate_finished(row: Mapping[str, Any]) -> None:
    required = {"type", "protocol", "status", "score_claims", "actions"}
    if set(row) != required:
        raise IPCError("worker finish fields drift")
    if row["type"] != "finished" or row["protocol"] != PROTOCOL:
        raise IPCError("worker finish protocol drift")
    if row["status"] != "clean" or row["score_claims"] is not False:
        raise IPCError("worker did not finish score-free and cleanly")
    if type(row["actions"]) is not int or row["actions"] < 0:
        raise IPCError("invalid worker action count")


@dataclass(frozen=True)
class SmokeReceipt:
    """Normalized result of a real subprocess IPC smoke."""

    protocol: str
    worker_path: str
    worker_base_class: str
    frames: int
    action_digests: tuple[str, ...]
    modes: tuple[str, ...]
    stderr_sha256: str
    score_boundary: Mapping[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "worker_path": self.worker_path,
            "worker_base_class": self.worker_base_class,
            "frames": self.frames,
            "action_digests": list(self.action_digests),
            "modes": list(self.modes),
            "stderr_sha256": self.stderr_sha256,
            "score_boundary": dict(self.score_boundary),
        }


def run_smoke(worker_path: Path, *, frames: int = 3,
              timeout_s: float = 10.0) -> dict[str, Any]:
    """Start one external worker and validate a bounded host/worker session."""
    if not worker_path.is_file():
        raise IPCError("worker path does not exist")
    messages = build_messages(frames)
    requests = messages[1:-1]
    payload = "".join(_line(message) + "\n" for message in messages)
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"}
    try:
        process = subprocess.Popen(
            [sys.executable, str(worker_path)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="strict", cwd=str(worker_path.parent),
            env=env,
        )
        stdout, stderr = process.communicate(payload, timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.communicate()
        raise IPCError("worker timeout; do not retry this smoke") from exc
    if process.returncode != 0:
        raise IPCError(f"worker exit code {process.returncode}")
    if stderr:
        raise IPCError("worker emitted unsolicited stderr")
    rows = _parse_lines(stdout)
    if len(rows) != frames + 2:
        raise IPCError("worker response count mismatch")
    _validate_hello(rows[0])
    actions = []
    modes = []
    for request, row in zip(requests, rows[1:-1]):
        actions.append(_validate_action(row, request))
        modes.append(actions[-1]["mode"])
    _validate_finished(rows[-1])
    if rows[-1]["actions"] != frames:
        raise IPCError("worker finish action count mismatch")
    receipt = SmokeReceipt(
        protocol=PROTOCOL,
        worker_path=worker_path.name,
        worker_base_class=WORKER_BASE_CLASS,
        frames=frames,
        action_digests=tuple(item["action_digest"] for item in actions),
        modes=tuple(modes),
        stderr_sha256=digest(stderr.encode("utf-8")),
        score_boundary={
            "physical_trials": 0,
            "model_scores": 0,
            "official_aspire_score_claimed": False,
        },
    )
    return receipt.as_dict()


if __name__ == "__main__":
    receipt = run_smoke(HERE / "policy_worker.py")
    print(json.dumps(receipt, indent=2, sort_keys=True))
