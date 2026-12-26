import tempfile
import unittest
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from record_provenance import build  # noqa: E402


class ProvenanceTest(unittest.TestCase):
    def test_hashes_all_files_and_rejects_partial(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "pi05_libero"
            for name, content in {
                "params/manifest.ocdbt": b"manifest",
                "params/_METADATA": b"metadata",
                "params/_sharding": b"sharding",
                "params/extra": b"extra",
            }.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            value = build(checkpoint=root, openpi_repo=Path(td) / "openpi", config_name="pi05_libero")
            self.assertEqual(value["checkpoint_file_count"], 4)
            self.assertEqual(len(value["checkpoint_digest"]), 64)
            partial = Path(td) / "pi05_libero.partial"
            partial.mkdir()
            for name in ("manifest.ocdbt", "_METADATA", "_sharding"):
                p = partial / "params" / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"x")
            with self.assertRaises(ValueError):
                build(checkpoint=partial, openpi_repo=Path(td) / "openpi", config_name="pi05_libero")


if __name__ == "__main__":
    unittest.main()
