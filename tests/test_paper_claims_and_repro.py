import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "verify_paper_claims_and_repro.py"
SPEC = importlib.util.spec_from_file_location("verify_paper_claims_and_repro", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class PaperClaimAuditTest(unittest.TestCase):
    def test_committed_claims_pass(self) -> None:
        result = MODULE.verify(ROOT)
        self.assertEqual(result["status"], "PASS", result)
        self.assertEqual(result["fail_count"], 0)
        self.assertGreaterEqual(result["pass_count"], 8)

    def test_signed_pace_drop_is_lockstep_minus_pace(self) -> None:
        result = MODULE.verify(ROOT)
        pace = next(item for item in result["checks"]
                    if item["claim_id"] == "P0-7.pace_table_and_formula")
        self.assertTrue(pace["observed"]["sign_formula_ok"])


if __name__ == "__main__":
    unittest.main()
