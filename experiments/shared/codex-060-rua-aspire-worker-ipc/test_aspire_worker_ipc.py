import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "codex-033-rua-aspire"))

import aspire_external as external  # noqa: E402
from aspire_worker_ipc import IpcError, PROTOCOL, run_external_policy  # noqa: E402


POLICY = r'''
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
        await self.api.done(reason="isolated worker smoke")
        return {"worker_process": "child", "observation_id": observation.id}
'''


LOCAL_IMPORT_POLICY = r'''
from aspire_runtime.local_support import BasePolicy, POLICY_MARKER

class Policy(BasePolicy):
    def __init__(self, api):
        self.api = api

    async def interact(self):
        await self.api.done(reason=POLICY_MARKER)
'''

MODEL_POLICY = r'''
class BasePolicy:
    pass

class Policy(BasePolicy):
    def __init__(self, api):
        self.api = api

    async def handshake(self):
        return tuple(self.api.policy_available_keys)

    async def interact(self):
        async with self.api.model.request(route="ipc-test").attempt() as report:
            report["status"] = "ok"
        await self.api.give_up(reason="metered model request smoke")
'''
BAD_POLICY = r'''
class BasePolicy:
    pass

class Policy(BasePolicy):
    def __init__(self, api):
        self.api = api

    async def handshake(self):
        return tuple(self.api.policy_available_keys)

    async def interact(self):
        await self.api.read(["exam/instruction", "view/front/rgb"])
        await self.api.give_up(reason="should not be reached")
'''


class AspireWorkerIpcTest(unittest.TestCase):
    def _policy_root(self, directory: Path, source: str) -> Path:
        root = external.synthetic_policy_root(directory / "policy")
        (root / "policy.py").write_text(source, encoding="utf-8")
        return root

    @staticmethod
    def _task():
        return {
            "suite": "libero_spatial",
            "task_id": 0,
            "seed_index": 0,
            "init_state_id": 47,
            "sealed_holdout_touched": False,
        }

    @staticmethod
    def _run(policy_root: Path):
        return run_external_policy(
            policy_root=policy_root,
            task=AspireWorkerIpcTest._task(),
            phase="exam",
            seed=2234,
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

    def test_external_policy_runs_in_child_and_keeps_score_boundary(self):
        with TemporaryDirectory() as name:
            receipt = self._run(self._policy_root(Path(name), POLICY))
        self.assertEqual(receipt["transport"]["protocol"], PROTOCOL)
        self.assertTrue(receipt["transport"]["process_isolated"])
        self.assertEqual(receipt["transport"]["worker_returncode"], 0)
        self.assertEqual(receipt["score_boundary"]["physical_trials"], 0)
        self.assertEqual(receipt["score_boundary"]["model_scores"], 0)
        self.assertFalse(receipt["score_boundary"]["official_aspire_score_claimed"])
        self.assertEqual(receipt["trace"]["declaration"], "done")
        self.assertEqual(
            [event["op"] for event in receipt["trace"]["events"]],
            ["read", "action", "done"],
        )
        self.assertEqual(receipt["trace"]["events"][1]["executed_steps"], 2)
        self.assertTrue(receipt["manifest"]["official_policy_format"])

    def test_real_policy_layout_imports_local_runtime_package_in_child(self):
        with TemporaryDirectory() as name:
            root = self._policy_root(Path(name), LOCAL_IMPORT_POLICY)
            (root / "aspire_runtime" / "__init__.py").write_text("", encoding="utf-8")
            (root / "aspire_runtime" / "local_support.py").write_text(
                "class BasePolicy:\n    pass\nPOLICY_MARKER = 'local-runtime-import-ok'\n",
                encoding="utf-8",
            )
            receipt = self._run(root)
        self.assertEqual(receipt["transport"]["worker_returncode"], 0)
        self.assertEqual(receipt["trace"]["declaration"], "done")
        self.assertEqual(
            receipt["trace"]["events"][-1]["reason"], "local-runtime-import-ok"
        )

    def test_policy_model_attempt_is_reported_without_gateway_score(self):
        with TemporaryDirectory() as name:
            receipt = self._run(self._policy_root(Path(name), MODEL_POLICY))
        rows = receipt["trace"]["model_usage"]["by_source"]["policy"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["method"], "api.model.report")
        self.assertRegex(rows[0]["response_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(receipt["trace"]["declaration"], "give_up")
    def test_permission_denial_fails_closed_across_process_boundary(self):
        with TemporaryDirectory() as name:
            with self.assertRaises(IpcError):
                self._run(self._policy_root(Path(name), BAD_POLICY))


if __name__ == "__main__":
    unittest.main()
