from pathlib import Path
import importlib.util
import sys
import unittest

HERE = Path(__file__).resolve().parent
TARGET = Path.cwd() / "experiments/shared/codex-039-pi05-openpi-compat/replay_cpu.py"
spec = importlib.util.spec_from_file_location("codex039_replay_cpu", TARGET)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
assert spec.loader is not None
spec.loader.exec_module(module)


class ReplaySubsetSchemaTest(unittest.TestCase):
    def test_accepts_current_and_future_numeric_subset_versions(self):
        self.assertTrue(module._is_paired_subset_schema("vla-diag-v2-paired-pilot-subset-v1"))
        self.assertTrue(module._is_paired_subset_schema("vla-diag-v2-paired-pilot-subset-v2"))
        self.assertTrue(module._is_paired_subset_schema("vla-diag-v2-paired-pilot-subset-v99"))
        self.assertTrue(module._is_paired_subset_schema("vla-diag-v2-full-process-paired-subset-v1"))
        self.assertTrue(module._is_paired_subset_schema("vla-diag-v2-full-process-paired-subset-v99"))

    def test_text_artifact_hashes_ignore_crlf_checkout_conversion(self):
        self.assertEqual(module._normalized_text_bytes(b"a\r\nb\r\n"), b"a\nb\n")

    def test_rejects_unversioned_or_wrong_family(self):
        for value in ("", "vla-diag-v2", "vla-diag-v2-paired-pilot-subset", "vla-diag-v3-paired-pilot-subset-v2"):
            self.assertFalse(module._is_paired_subset_schema(value))


if __name__ == "__main__":
    unittest.main()
