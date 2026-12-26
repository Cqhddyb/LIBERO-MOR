from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import promote_ten_policy as release


class TenPolicyReleaseTests(unittest.TestCase):
    def test_source_audit_is_authoritative_and_has_ten_models(self):
        info = release.validate_sources()
        audit = info["audit"]
        self.assertEqual(audit["core_n"], 5255)
        self.assertEqual(audit["pace_n"], 1560)
        self.assertEqual(audit["rank_stability"]["Clean"]["n_ranked_models"], 10)
        self.assertEqual(set(info["cards"]), set(release.MODEL_IDS))

    def test_release_is_self_contained_and_score_free(self):
        value = release.build_release(copy_files=True)
        self.assertTrue(release.validate_release(value))
        self.assertEqual(value["model_count"], 10)
        self.assertEqual(value["score_boundary"]["physical_trials"], 0)
        self.assertFalse(value["score_boundary"]["official_score_imported"])
        self.assertFalse(value["score_boundary"]["rua_claims_made"])
        for model_id in release.MODEL_IDS:
            self.assertTrue((release.HERE / value["models"][model_id]["card_path"]).is_file())
        table1 = (release.RELEASE / "table1_multidim_capabilities.md").read_text(encoding="utf-8")
        table_rows = [line for line in table1.splitlines() if line.startswith("|") and not line.startswith("| ---") and "Model" not in line]
        self.assertEqual(len(table_rows), 10)
        table2 = (release.RELEASE / "table2_stage7_pace_closed_loop.md").read_text(encoding="utf-8")
        pace_rows = [line for line in table2.splitlines() if line.startswith("|") and not line.startswith("| ---") and "Policy" not in line]
        self.assertEqual(len(pace_rows), 10)

    def test_release_digest_detects_mutation(self):
        value = release.build_release(copy_files=True)
        broken = json.loads(json.dumps(value))
        broken["model_count"] = 9
        with self.assertRaises(release.ReleaseError):
            release.validate_release(broken, check_digest=False)

    def test_missing_source_is_not_silently_replaced(self):
        with self.assertRaises(release.ReleaseError):
            old = release.BASE_CARD_FILES["openvla_oft"]
            release.BASE_CARD_FILES["openvla_oft"] = old.with_name("missing-card.json")
            try:
                release.validate_sources()
            finally:
                release.BASE_CARD_FILES["openvla_oft"] = old

    def test_cli_writes_valid_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "release.json"
            self.assertEqual(release.main(["--out", str(out)]), 0)
            value = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(release.validate_release(value))


if __name__ == "__main__":
    unittest.main()
