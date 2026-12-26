"""Connect one Codex 071 matrix row to the isolated Worker IPC boundary.

This is a score-free integration smoke: a synthetic Policy(BasePolicy) runs in
a child process, the host receives its trace, and Codex 070 validates the same
trace as a Direct Exam and a Transfer Exam admission. No simulator or model
score is involved.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IPC_DIR = ROOT / "experiments" / "shared" / "codex-060-rua-aspire-worker-ipc"
ADMISSION_DIR = ROOT / "experiments" / "shared" / "codex-070-rua-rsi-transfer-admission"
for path in (IPC_DIR, ADMISSION_DIR, IPC_DIR.parent / "codex-033-rua-aspire"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from aspire_worker_ipc import run_external_policy  # noqa: E402
import aspire_external as external  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "rsi_transfer_admission", ADMISSION_DIR / "rsi_transfer_admission.py"
)
if _spec is None or _spec.loader is None:
    raise ImportError("cannot load Codex 070 admission")
admission = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(admission)

PROTOCOL = "vla-diag-rua-rsi-firstwave-ipc-smoke-v1"
EXPERIMENT = "codex-072-rua-rsi-firstwave-ipc-smoke"
POLICY = """
class BasePolicy:
    pass

class Policy(BasePolicy):
    def __init__(self, api):
        self.api = api

    async def handshake(self):
        return tuple(self.api.policy_available_keys)

    async def interact(self):
        observation = await self.api.read(["exam/instruction", "exam/frame"])
        await self.api.action(
            qpos=[0.0, 0.0],
            steps=2,
            decision_basis={"observation_id": observation.id},
        )
        await self.api.done(reason="codex-072 isolated worker smoke")
        return {"observation_id": observation.id}
"""


def _policy_root(directory: Path) -> Path:
    root = external.synthetic_policy_root(directory / "policy")
    (root / "policy.py").write_text(POLICY, encoding="utf-8")
    return root


def _task() -> dict[str, Any]:
    # The existing ASPIRE-shaped host requires a positive integer task ID. The
    # human-readable RoboDojo task remains in the Codex 071 admission request.
    return {
        "suite": "robodojo",
        "task_id": 1,
        "seed_index": 0,
        "init_state_id": 0,
        "sealed_holdout_touched": False,
    }


def _run_ipc(policy_root: Path) -> dict[str, Any]:
    return run_external_policy(
        policy_root=policy_root,
        task=_task(),
        phase="exam",
        seed=0,
        available_keys=["exam/instruction", "exam/frame"],
        step_budget=20,
        observation_provider=lambda frame, keys: {
            key: {"frame": frame, "key": key} for key in keys
        },
        action_executor=lambda payload, steps: {
            "executed_steps": steps,
            "simulation_steps": steps,
        },
        independent_check_passed=False,
        timeout_s=20.0,
    )


def _admission_events(trace: Mapping[str, Any], manifest_sha256: str) -> list[dict[str, Any]]:
    events = [{
        "op": "knowledge_read",
        "path": "skills/grasp.py",
        "manifest_sha256": manifest_sha256,
    }]
    for row in trace.get("events", []):
        if isinstance(row, Mapping) and isinstance(row.get("op"), str):
            events.append({"op": row["op"]})
    return events


def run_smoke() -> dict[str, Any]:
    with TemporaryDirectory(prefix="codex072-") as name:
        root = _policy_root(Path(name))
        ipc = _run_ipc(root)
    manifest = "sha256  skills/grasp.py\nsha256  lessons/grasp.md\n"
    manifest_sha256 = admission.bytes_digest(manifest.encode("utf-8"))
    snapshot = {
        "read_only": True,
        "manifest_sha256": manifest_sha256,
        "root_paths": ["skills", "lessons"],
        "file_count": 2,
    }
    events = _admission_events(ipc["trace"], manifest_sha256)
    common = {
        "workspace": {
            "workspace_id": "direct-w0",
            "source_workspace_id": "playground-w0",
            "fresh": True,
            "reset_allowed": False,
            "skill_write_allowed": False,
        },
        "frozen_manifest": manifest,
        "frozen_snapshot": snapshot,
        "events": events,
        "declaration": {"kind": "done", "declared": True},
        "score_eligible": True,
    }
    direct_request = {
        "run_id": "rsi-direct-robodojo-align-blocks-s0-clean",
        "phase": "direct_exam",
        "task": {"suite": "robodojo", "task_id": 1, "name": "align_blocks"},
        "seed": 0,
        "condition": "clean",
        "source_playground_id": "rsi-pg-robodojo-align-blocks-s0",
    }
    direct = admission.build_admission(request=direct_request, **common)
    transfer_common = dict(common)
    transfer_common["workspace"] = dict(common["workspace"],
                                       workspace_id="transfer-w0",
                                       source_workspace_id="direct-w0")
    transfer_request = dict(direct_request,
        run_id="rsi-transfer-robodojo-align-blocks-s0-clean",
        phase="transfer_exam",
        source_exam_id=direct_request["run_id"],
        source_frozen_manifest_sha256=manifest_sha256,
    )
    transfer = admission.build_admission(request=transfer_request, **transfer_common)
    result = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "ipc": ipc,
        "direct_admission": direct,
        "transfer_admission": transfer,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
        },
        "sealed_holdout_touched": False,
    }
    result["receipt_sha256"] = admission.digest(result)
    return result


def main() -> int:
    result = run_smoke()
    print(json.dumps({
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "worker_returncode": result["ipc"]["transport"]["worker_returncode"],
        "direct_status": result["direct_admission"]["status"],
        "transfer_status": result["transfer_admission"]["status"],
        "official_score_imported": result["score_boundary"]["official_score_imported"],
        "receipt_sha256": result["receipt_sha256"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
