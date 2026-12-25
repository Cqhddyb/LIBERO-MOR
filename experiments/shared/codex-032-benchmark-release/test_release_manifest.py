import importlib.util
from pathlib import Path
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("release_manifest_under_test",
                                              HERE / "release_manifest.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ReleaseManifest(unittest.TestCase):
    def test_import_paths_are_independent_of_working_directory(self):
        with tempfile.TemporaryDirectory() as name:
            previous = Path.cwd()
            try:
                import os
                os.chdir(name)
                card = MODULE.canonical_card(
                    MODULE.TEN / MODULE.CARD_FILES[MODULE.MODEL_ORDER[0]],
                    MODULE.MODEL_ORDER[0],
                )
            finally:
                os.chdir(previous)
        self.assertEqual(card["model_id"], MODULE.MODEL_ORDER[0])

    def test_build_preserves_completed_and_pending_boundaries(self):
        manifest = MODULE.build()
        self.assertEqual(
            [row["model_id"] for row in manifest["completed_models"]],
            list(MODULE.MODEL_ORDER),
        )
        self.assertEqual(
            [row["model_id"] for row in manifest["pending_models"]],
            list(MODULE.PENDING_MODELS),
        )
        self.assertFalse(manifest["evidence_boundary"]["rua_claims_made"])
        self.assertEqual(manifest["evidence_boundary"]["new_physical_trials"], 0)

    def test_verify_rejects_manifest_drift(self):
        manifest = MODULE.build()
        manifest["completed_models"][0]["status"] = "pending"
        with self.assertRaises(ValueError):
            MODULE.verify(manifest)


if __name__ == "__main__":
    unittest.main()
