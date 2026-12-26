from pathlib import Path
import hashlib
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import execute_benchmark


class ManifestHashPortabilityTest(unittest.TestCase):
    def test_v2_hash_is_line_ending_independent(self):
        value = {
            "schema_version": "vla-diag-manifest-v2",
            "benchmark": {"protocol_version": "vla-diag-v2"},
            "entries": [{"variant_id": "x", "severity": 0}],
        }
        canonical = json.dumps(value, indent=2, ensure_ascii=True, sort_keys=False) + "\n"
        lf = canonical.encode("utf-8")
        crlf = canonical.replace("\n", "\r\n").encode("utf-8")
        self.assertEqual(
            execute_benchmark.manifest_digest(value, lf),
            execute_benchmark.manifest_digest(value, crlf),
        )
        self.assertEqual(
            execute_benchmark.manifest_digest(value, lf),
            execute_benchmark.manifest_api.manifest_sha256(value),
        )

    def test_legacy_hash_remains_raw_bytes(self):
        value = {"schema_version": "legacy", "entries": []}
        lf = b'{"schema_version":"legacy","entries":[]}\n'
        crlf = lf.replace(b"\n", b"\r\n")
        self.assertEqual(
            execute_benchmark.manifest_digest(value, lf),
            hashlib.sha256(lf).hexdigest(),
        )
        self.assertNotEqual(
            execute_benchmark.manifest_digest(value, lf),
            execute_benchmark.manifest_digest(value, crlf),
        )

    def test_current_core_hash_matches_frozen_gate(self):
        path = ROOT / "experiments" / "shared" / "vla-diag-v2-robustness" / "manifest_v2_core.json"
        raw = path.read_bytes()
        value = json.loads(raw)
        self.assertEqual(
            execute_benchmark.manifest_digest(value, raw),
            "ce107f07ee20755d3e05bf27b9b7dcbd066fa3dc6339e11c3067f5fc79f86173",
        )


if __name__ == "__main__":
    unittest.main()
