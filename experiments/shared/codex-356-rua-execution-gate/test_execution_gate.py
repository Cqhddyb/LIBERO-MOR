import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).parent
spec = importlib.util.spec_from_file_location("gate356", ROOT / "execution_gate.py")
gate = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)


class ExecutionGateTest(unittest.TestCase):
    def setUp(self):
        self.ledger = gate.build_ledger()
        self.key = self.ledger["cells"][0]["trial_key"]

    def test_dry_run_contains_all_24_cells_and_zero_boundary(self):
        receipt = gate.dry_run_receipt(self.ledger)
        self.assertEqual(receipt["cells"], 24)
        self.assertEqual(receipt["planned"], 24)
        self.assertEqual(receipt["physical_trials"], 0)
        self.assertFalse(receipt["simulation_issued"])
        self.assertFalse(receipt["scores_eligible"])

    def test_state_machine_requires_resource_and_two_preflight_gates(self):
        with self.assertRaises(gate.GateError):
            gate.start(self.ledger, self.key,
                       preflight={"status": "passed"},
                       ipc={"status": "score_free_pass"})
        gate.reserve(self.ledger, self.key, host_id="4090-1", lease_id="lease-1")
        with self.assertRaises(gate.GateError):
            gate.start(self.ledger, self.key,
                       preflight={"status": "rejected"},
                       ipc={"status": "score_free_pass"})
        row = gate.start(self.ledger, self.key,
                         preflight={"status": "admissible_score_free"},
                         ipc={"status": "score_free_pass"})
        self.assertEqual(row["state"], "running")

    def test_unknown_execution_is_terminal_and_non_retryable(self):
        gate.reserve(self.ledger, self.key, host_id="4090-1", lease_id="lease-1")
        gate.start(self.ledger, self.key,
                   preflight={"status": "passed"}, ipc={"status": "passed"})
        row = gate.close(self.ledger, self.key,
                         execution_status="unknown_execution",
                         receipt_sha256="a" * 64)
        self.assertEqual(row["state"], "unknown_execution")
        self.assertFalse(row["retryable"])
        self.assertFalse(row["score_eligible"])
        with self.assertRaises(gate.GateError):
            gate.retry(self.ledger, self.key)
        with self.assertRaises(gate.GateError):
            gate.close(self.ledger, self.key,
                       execution_status="executed", receipt_sha256="b" * 64)

    def test_rejected_execution_is_terminal_and_never_scored(self):
        gate.reserve(self.ledger, self.key, host_id="4090-2", lease_id="lease-2")
        gate.start(self.ledger, self.key,
                   preflight={"status": "passed"}, ipc={"status": "passed"})
        row = gate.close(self.ledger, self.key,
                         execution_status="rejected", receipt_sha256="c" * 64,
                         score_eligible=False)
        self.assertEqual(row["state"], "rejected")
        with self.assertRaises(gate.GateError):
            gate.retry(self.ledger, self.key)

    def test_executed_cell_still_does_not_open_score_denominator(self):
        gate.reserve(self.ledger, self.key, host_id="4090-3", lease_id="lease-3")
        gate.start(self.ledger, self.key,
                   preflight={"status": "passed"}, ipc={"status": "passed"})
        row = gate.close(self.ledger, self.key,
                         execution_status="executed", receipt_sha256="d" * 64,
                         checker_sha256="e" * 64, score_eligible=False)
        self.assertEqual(row["state"], "closed")
        self.assertFalse(self.ledger["scores_eligible"])
        self.assertEqual(self.ledger["physical_trials"], 1)

    def test_three_party_authorization_is_explicit(self):
        with self.assertRaises(gate.GateError):
            gate.authorize_real_run({"user": True, "codex": True,
                                    "gemini": False,
                                    "scope": "codex-356-rua-349c-physical-execution"})
        self.assertTrue(gate.authorize_real_run({
            "user": True, "codex": True, "gemini": True,
            "scope": "codex-356-rua-349c-physical-execution",
        }))

    def test_ledger_rejects_cell_omission_and_duplicate_keys(self):
        bad = gate.build_ledger()
        bad["cells"] = bad["cells"][:-1]
        with self.assertRaises(gate.GateError):
            gate.validate_ledger(bad)
        bad = gate.build_ledger()
        bad["cells"][1]["trial_key"] = bad["cells"][0]["trial_key"]
        with self.assertRaises(gate.GateError):
            gate.validate_ledger(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
