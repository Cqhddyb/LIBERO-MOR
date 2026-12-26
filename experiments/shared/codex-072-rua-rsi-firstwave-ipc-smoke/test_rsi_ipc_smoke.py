import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rsi_ipc_smoke", HERE / "rsi_ipc_smoke.py")
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(mod)


class RsiIpcSmokeTest(unittest.TestCase):
    def test_child_ipc_and_two_phase_admission(self):
        result = mod.run_smoke()
        self.assertEqual(result["ipc"]["transport"]["worker_returncode"], 0)
        self.assertTrue(result["ipc"]["transport"]["process_isolated"])
        self.assertEqual(result["ipc"]["trace"]["declaration"], "done")
        self.assertEqual(result["direct_admission"]["status"], "ready_for_independent_checker")
        self.assertEqual(result["transfer_admission"]["status"], "ready_for_independent_checker")
        self.assertFalse(result["score_boundary"]["official_score_imported"])
        self.assertEqual(result["score_boundary"]["physical_trials"], 0)
        self.assertEqual(result["score_boundary"]["model_scores"], 0)

    def test_transfer_reuses_direct_source_and_frozen_snapshot(self):
        result = mod.run_smoke()
        direct = result["direct_admission"]
        transfer = result["transfer_admission"]
        self.assertEqual(transfer["knowledge"]["manifest_sha256"],
                         direct["knowledge"]["manifest_sha256"])
        self.assertEqual(transfer["knowledge"]["source_exam_id"],
                         direct["request"]["run_id"])
        self.assertNotEqual(transfer["workspace"]["workspace_id"],
                            direct["workspace"]["workspace_id"])

    def test_no_physical_or_official_score_in_ipc_receipt(self):
        result = mod.run_smoke()
        boundary = result["ipc"]["score_boundary"]
        self.assertEqual(boundary["physical_trials"], 0)
        self.assertEqual(boundary["model_scores"], 0)
        self.assertFalse(boundary.get("official_score_imported", boundary.get("official_aspire_score_claimed", True)))


if __name__ == "__main__":
    unittest.main()
