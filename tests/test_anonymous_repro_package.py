import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_anonymous_repro_package import build


ROOT = Path(__file__).resolve().parents[1]


class AnonymousReproPackageTest(unittest.TestCase):
    def test_package_builds_from_passing_audit_and_preserves_binding_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = build(Path(directory))
            self.assertEqual(manifest["audit_status"], "PASS")
            self.assertGreaterEqual(len(manifest["files"]), 25)
            bindings = {item["id"]: item for item in manifest["paper_bindings"]}
            self.assertEqual(bindings["Figure 2"]["status"], "BOUND")
            self.assertEqual(bindings["Figure 3"]["status"], "BOUND")
            self.assertEqual(bindings["Figure 5"]["status"], "BOUND")
            self.assertEqual(bindings["Figure 1"]["status"], "BLOCKED")
            self.assertEqual(bindings["Figure 4"]["status"], "BOUND")
            package_manifest = json.loads((Path(directory) / "MANIFEST.json").read_text(encoding="utf-8"))
            paths = {item["path"] for item in package_manifest["files"]}
            self.assertIn("paper/main.tex", paths)
            self.assertIn("scripts/verify_paper_claims_and_repro.py", paths)
            self.assertIn("scripts/render_cross_model_figure4.py", paths)


if __name__ == "__main__":
    unittest.main()
