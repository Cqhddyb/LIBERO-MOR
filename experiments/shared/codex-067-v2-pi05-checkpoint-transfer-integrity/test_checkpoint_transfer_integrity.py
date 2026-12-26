import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checkpoint_transfer_integrity as c


def make_checkpoint(root: Path) -> None:
    for name, content in {
        "params/manifest.ocdbt": b"manifest",
        "params/_METADATA": b"metadata",
        "params/_sharding": b"sharding",
        "params/ocdbt.process_0/d/shard-a": b"large-shard-a",
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


class CheckpointTransferIntegrityTest(unittest.TestCase):
    def test_exact_manifest_passes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "pi05_libero"
            make_checkpoint(root)
            expected = c.collect_manifest(root)
            receipt = c.verify_checkpoint(checkpoint=root, expected=expected)
            self.assertEqual(receipt["status"], "passed")
            self.assertEqual(receipt["checkpoint_file_count"], 4)
            self.assertEqual(receipt["physical_trials"], 0)

    def test_missing_large_shard_rejected_even_with_markers(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "source"
            target = Path(td) / "target"
            make_checkpoint(source)
            make_checkpoint(target)
            expected = c.collect_manifest(source)
            (target / "params/ocdbt.process_0/d/shard-a").unlink()
            with self.assertRaises(c.IntegrityError):
                c.verify_checkpoint(checkpoint=target, expected=expected)

    def test_changed_bytes_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "source"
            target = Path(td) / "target"
            make_checkpoint(source)
            make_checkpoint(target)
            expected = c.collect_manifest(source)
            (target / "params/ocdbt.process_0/d/shard-a").write_bytes(b"changed")
            with self.assertRaises(c.IntegrityError):
                c.verify_checkpoint(checkpoint=target, expected=expected)

    def test_extra_file_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "source"
            target = Path(td) / "target"
            make_checkpoint(source)
            make_checkpoint(target)
            expected = c.collect_manifest(source)
            (target / "unexpected.tmp").write_bytes(b"partial-copy-marker")
            with self.assertRaises(c.IntegrityError):
                c.verify_checkpoint(checkpoint=target, expected=expected)


if __name__ == "__main__":
    unittest.main()
