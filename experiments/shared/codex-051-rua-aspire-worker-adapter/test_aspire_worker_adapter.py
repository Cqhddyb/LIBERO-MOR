"""Contract tests for the ASPIRE-shaped VLA-Diag worker adapter."""
from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile
import unittest

from aspire_worker_adapter import (
    AdapterError,
    AspireHostApi,
    build_adapter_receipt,
)
from roborsi_live_host import HostConfig, HostError, LiveHost
import aspire_external as external


TASK = {
    "suite": "libero_spatial",
    "task_id": 0,
    "seed_index": 0,
    "init_state_id": 41,
    "sealed_holdout_touched": False,
}
KEYS = ["exam/instruction", "exam/frame"]


def provider(frame, keys):
    values = {
        "exam/instruction": "place the block",
        "exam/frame": frame,
    }
    return {key: values[key] for key in keys}


def executor(payload, steps):
    return {"executed_steps": steps, "simulation_steps": steps}


class GoodPolicy:
    def __init__(self, api):
        self.api = api

    async def handshake(self):
        return self.api.policy_available_keys

    async def interact(self):
        instruction = (await self.api.read("exam/instruction")).result
        self.seen_instruction = instruction
        await self.api.action({"action_type": "joint_delta", "delta": [0.0]}, steps=2)
        return await self.api.done(reason="host-side check will decide")


class DeniedReadPolicy:
    def __init__(self, api):
        self.api = api

    async def interact(self):
        try:
            await self.api.read(["exam/instruction", "view/wrist/rgb"])
        except (AdapterError, HostError):
            return await self.api.give_up(reason="permission denied")
        raise AssertionError("unauthorized read unexpectedly succeeded")


class ResetInExamPolicy:
    def __init__(self, api):
        self.api = api

    async def interact(self):
        with _raises(AdapterError):
            await self.api.reset()
        return await self.api.done(declaration_source="adapter")


class _raises:
    """Tiny async-friendly context manager used only to keep the fixture clear."""
    def __init__(self, exc):
        self.exc = exc

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            raise AssertionError(f"expected {self.exc.__name__}")
        if not issubclass(exc_type, self.exc):
            return False
        return True


class AspireWorkerAdapterTest(unittest.TestCase):
    def _root(self, name):
        return external.synthetic_policy_root(Path(name) / "policy")

    def test_documented_api_maps_to_host_and_keeps_score_free_boundary(self):
        with tempfile.TemporaryDirectory() as name:
            receipt = build_adapter_receipt(
                policy_root=self._root(name), task=TASK, phase="exam", seed=7,
                available_keys=KEYS, step_budget=3,
                observation_provider=provider, action_executor=executor,
                policy_type=GoodPolicy, independent_check_passed=True,
            )
            trace = receipt["trace"]
            self.assertTrue(trace["autonomous_success"])
            self.assertEqual([event["op"] for event in trace["events"]],
                             ["read", "action", "done"])
            self.assertEqual(trace["events"][1]["executed_steps"], 2)
            self.assertFalse(receipt["adapter"]["official_score_imported"])
            self.assertEqual(receipt["score_boundary"]["model_scores"], 0)
            self.assertEqual(receipt["adapter"]["protocol"],
                             "vla-diag-rua-aspire-worker-adapter-v1")

    def test_atomic_permission_denial_is_recorded_and_does_not_deliver_partial_observation(self):
        with tempfile.TemporaryDirectory() as name:
            receipt = build_adapter_receipt(
                policy_root=self._root(name), task=TASK, phase="exam", seed=8,
                available_keys=KEYS, step_budget=1,
                observation_provider=provider, action_executor=executor,
                policy_type=DeniedReadPolicy, independent_check_passed=False,
            )
            event = receipt["trace"]["events"][0]
            self.assertEqual(event["op"], "read")
            self.assertEqual(event["delivered_keys"], [])
            self.assertEqual(event["denied_keys"], ["view/wrist/rgb"])
            self.assertFalse(receipt["trace"]["autonomous_success"])

    def test_exam_rejects_reset_and_adapter_declaration_is_not_autonomous(self):
        with tempfile.TemporaryDirectory() as name:
            receipt = build_adapter_receipt(
                policy_root=self._root(name), task=TASK, phase="exam", seed=9,
                available_keys=KEYS, step_budget=1,
                observation_provider=provider, action_executor=executor,
                policy_type=ResetInExamPolicy, independent_check_passed=True,
            )
            self.assertEqual(receipt["trace"]["events"][0]["op"], "done")
            self.assertFalse(receipt["trace"]["autonomous_success"])
            self.assertEqual(receipt["trace"]["declaration"], "done")

    def test_response_result_and_capture_ref_match_documented_shape(self):
        with tempfile.TemporaryDirectory() as name:
            policy = external.synthetic_policy_root(Path(name) / "policy")
            manifest = external.build_manifest(
                policy, adapter_revision="c051000", requested_keys=KEYS,
                available_keys=KEYS, policy_id="fixture")
            host = LiveHost(
                HostConfig(phase="exam", seed=1, task=TASK,
                           available_keys=tuple(KEYS), step_budget=1,
                           manifest_sha256=manifest["manifest_sha256"]),
                observation_provider=provider, action_executor=executor)
            api = AspireHostApi(host)
            response = asyncio.run(api.read("exam/instruction", capture_ref=True))
            value, ref = response.result
            self.assertEqual(value, "place the block")
            self.assertTrue(ref.startswith("obs-"))
            self.assertEqual(response.request_id, ref)


if __name__ == "__main__":
    unittest.main()

