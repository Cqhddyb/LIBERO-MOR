"""Executable public-API conformance smoke for the ASPIRE RUA bridge.

The smoke uses only the VLA-Diag deterministic host seam.  It intentionally
creates no physical trial and never imports the official RoboRSIBench runtime.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for relative in (
    "codex-033-rua-aspire",
    "codex-044-rua-roborsibench-live-host",
    "codex-051-rua-aspire-worker-adapter",
):
    path = ROOT / relative
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import aspire_external as external  # noqa: E402
from aspire_worker_adapter import (  # noqa: E402
    ADAPTER_REVISION,
    AspireHostApi,
    build_adapter_receipt,
)

PROTOCOL = "vla-diag-rua-aspire-api-conformance-v1"
KEYS = ["exam/frame", "exam/instruction", "exam/step_budget"]
TASK = {"suite": "libero_spatial", "task_id": 0, "seed_index": 0,
        "init_state_id": 47, "sealed_holdout_touched": False}


def _observation_provider(frame: int, keys: tuple[str, ...]) -> Mapping[str, Any]:
    values = {
        "exam/frame": frame,
        "exam/instruction": "place the block",
        "exam/step_budget": {"remaining": max(0, 2 - frame)},
    }
    return {key: values[key] for key in keys}


def _action_executor(payload: Mapping[str, Any], steps: int) -> Mapping[str, int]:
    if "qpos" not in payload:
        raise AssertionError("official action shape was not forwarded")
    return {"executed_steps": steps, "simulation_steps": steps}


class OfficialShapePolicy:
    """A tiny worker that uses the public ASPIRE surface verbatim."""

    def __init__(self, api: AspireHostApi) -> None:
        self.api = api

    async def handshake(self):
        return self.api.policy_available_keys

    async def interact(self):
        frame_response = await self.api.read("exam/frame", capture_ref=True)
        assert frame_response.id
        assert frame_response.status == "completed"
        frame = frame_response.result
        _, frame_ref = frame
        action = await self.api.action(
            qpos=[0.0],
            valid_mask=[True],
            steps=1,
            decision_basis={"ref": frame_ref, "source": "explicit"},
            capture_ref=True,
        )
        assert action.id
        assert action.status == "completed"
        status = await self.api.request.status(action.id)
        assert status.result["execution_state"] == "executed"
        await self.api.policy.record(
            "program", {"source": "codex-056", "frame": frame_ref}
        )
        request = self.api.model.request(role="vision", model="local-sam")
        async with request.attempt() as report:
            report["provider_request_id"] = "synthetic-service-1"
            report["usage"] = {"input_tokens": 2, "output_tokens": 3}
        return await self.api.done(reason="public API conformance")


def self_test() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as name:
        policy_root = external.synthetic_policy_root(Path(name) / "policy")
        receipt = build_adapter_receipt(
            policy_root=policy_root,
            task=TASK,
            phase="exam",
            seed=2234,
            available_keys=KEYS,
            step_budget=2,
            observation_provider=_observation_provider,
            action_executor=_action_executor,
            policy_type=OfficialShapePolicy,
            independent_check_passed=True,
            policy_id="codex-056-api-conformance",
        )
        trace = receipt["trace"]
        ops = [event["op"] for event in trace["events"]]
        expected = ["read", "action", "request.status", "policy.record", "done"]
        if ops != expected:
            raise AssertionError(f"unexpected normalized events: {ops}")
        if receipt["score_boundary"]["physical_trials"] != 0:
            raise AssertionError("conformance smoke crossed score boundary")
        policy_rows = trace["model_usage"]["by_source"]["policy"]
        if len(policy_rows) != 1 or policy_rows[0]["method"] != "api.model.report":
            raise AssertionError("external model attempt was not metered once")
        return {
            "protocol": PROTOCOL,
            "status": "passed",
            "adapter_revision": ADAPTER_REVISION,
            "official_api_shape": True,
            "normalized_events": ops,
            "policy_usage_calls": len(policy_rows),
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "sealed_tasks_touched": False,
        }


def contract() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "adapter_revision": ADAPTER_REVISION,
        "required_surface": {
            "response": ["id", "status", "result", "attachments"],
            "api": [
                "read", "action", "request.status", "policy.record",
                "robot.plan_ee", "robot.plan_motion", "navigation.map",
                "model.call", "model.responses", "model.open", "model.coding",
                "model.request.attempt", "done", "give_up", "reset", "submit",
                "finish", "close",
            ],
        },
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--contract", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else contract()
    import json
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
