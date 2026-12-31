from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rua_aspire_ipc_smoke as smoke


class AspireIpcSmokeTest(unittest.TestCase):
    def test_host_payload_excludes_evaluator_state_and_success_predicate(self):
        messages = smoke.build_messages(4)
        self.assertEqual(len(messages), 6)
        self.assertTrue(all(not smoke._contains_forbidden(message)
                            for message in messages))
        for message in messages[1:-1]:
            self.assertNotIn("evaluator_state", message["observation"])
            self.assertNotIn("success_predicate", message["observation"])

    def test_real_subprocess_policy_produces_score_free_receipt(self):
        receipt = smoke.run_smoke(HERE / "policy_worker.py", frames=3)
        self.assertEqual(receipt["protocol"], smoke.PROTOCOL)
        self.assertEqual(receipt["worker_base_class"], "Policy(BasePolicy)")
        self.assertEqual(receipt["frames"], 3)
        self.assertEqual(len(receipt["action_digests"]), 3)
        self.assertEqual(receipt["modes"], ["hybrid"] * 3)
        self.assertEqual(receipt["score_boundary"]["physical_trials"], 0)
        self.assertEqual(receipt["score_boundary"]["model_scores"], 0)
        self.assertFalse(receipt["score_boundary"]["official_aspire_score_claimed"])

    def test_worker_receipt_is_request_bound_and_continuous(self):
        receipt = smoke.run_smoke(HERE / "policy_worker.py", frames=5)
        self.assertEqual(len(set(receipt["action_digests"])), 2)
        self.assertEqual(receipt["stderr_sha256"], smoke.digest(b""))

    def test_wrong_request_id_fails_closed_without_retry(self):
        source = '''
import json, sys
for raw in sys.stdin:
    req=json.loads(raw)
    if req.get("type")=="start":
        print(json.dumps({"type":"hello","protocol":"vla-diag-rua-aspire-ipc-smoke-v1","base_class":"Policy(BasePolicy)","entrypoint":"policy.py","policy_revision":"bad","continuous_action":True,"score_claims":False}),flush=True)
    elif req.get("type")=="observe":
        print(json.dumps({"type":"act","protocol":"vla-diag-rua-aspire-ipc-smoke-v1","request_id":"wrong","action":[0.0,0.0,0.0],"mode":"hybrid","action_digest":"bad","declaration":"x"}),flush=True)
    elif req.get("type")=="finish":
        print(json.dumps({"type":"finished","protocol":"vla-diag-rua-aspire-ipc-smoke-v1","status":"clean","score_claims":False,"actions":0}),flush=True)
'''
        with tempfile.TemporaryDirectory() as tmp:
            worker = Path(tmp) / "bad_worker.py"
            worker.write_text(source, encoding="utf-8")
            with self.assertRaises(smoke.IPCError):
                smoke.run_smoke(worker, frames=1)

    def test_skill_only_worker_is_rejected_before_a_score_receipt(self):
        source = '''
import json, sys
for raw in sys.stdin:
    req=json.loads(raw)
    if req.get("type")=="start":
        print(json.dumps({"type":"hello","protocol":"vla-diag-rua-aspire-ipc-smoke-v1","base_class":"Policy(BasePolicy)","entrypoint":"policy.py","policy_revision":"bad","continuous_action":True,"score_claims":False}),flush=True)
    elif req.get("type")=="observe":
        print(json.dumps({"type":"act","protocol":"vla-diag-rua-aspire-ipc-smoke-v1","request_id":req["request_id"],"action":["skill"],"mode":"hybrid","action_digest":"bad","declaration":"x"}),flush=True)
    elif req.get("type")=="finish":
        print(json.dumps({"type":"finished","protocol":"vla-diag-rua-aspire-ipc-smoke-v1","status":"clean","score_claims":False,"actions":1}),flush=True)
'''
        with tempfile.TemporaryDirectory() as tmp:
            worker = Path(tmp) / "bad_worker.py"
            worker.write_text(source, encoding="utf-8")
            with self.assertRaises(smoke.IPCError):
                smoke.run_smoke(worker, frames=1)

    def test_timeout_is_terminal_for_this_trial_and_not_retried(self):
        source = 'import time\ntime.sleep(5)\n'
        with tempfile.TemporaryDirectory() as tmp:
            worker = Path(tmp) / "slow_worker.py"
            worker.write_text(source, encoding="utf-8")
            with self.assertRaises(smoke.IPCError):
                smoke.run_smoke(worker, frames=1, timeout_s=0.05)


if __name__ == "__main__":
    unittest.main(verbosity=2)
