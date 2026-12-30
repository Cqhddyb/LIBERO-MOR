"""Source-only guard: editing the online instructions must not change the released kit."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle_pipes333 as kit


class Release(unittest.TestCase):
    def test_published_bytes(self):
        data = kit.assemble()
        expected = json.loads((kit.HERE / 'pipes_archive.json').read_bytes())
        self.assertEqual(expected, dict(files=len(kit.MEMBERS)+1, bytes=len(data),
                                        sha256=sha256(data).hexdigest()))

    def test_changed_byte_is_rejected(self):
        data = kit.assemble()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'changed.zip'
            path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, 'different archive'):
                kit.build(path, verify=True)
