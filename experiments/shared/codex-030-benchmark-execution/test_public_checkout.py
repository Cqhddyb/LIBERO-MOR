"""Guard the public Git checkout check without assuming that tests run in a Git repository."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_checkout as pc


class PublicCheckout(unittest.TestCase):
    def test_allowlist_is_literal(self):
        files = pc.files() | pc.OPTIONAL
        self.assertIn(pc.D+'factor_policy.py', files)
        self.assertIn(pc.D+'factor_projection.json', files)
        for name in files:
            self.assertRegex(name, r'^(?:scripts|experiments/shared)/[a-zA-Z_0-9./-]+\.(py|md|json|jsonl|csv)$')
            self.assertNotIn('..', name)
            if name.endswith('.jsonl'):
                self.assertTrue(name.endswith('smoke/episodes.jsonl'))

    def test_missing_or_nonregular_member_rejected_before_reading_blobs(self):
        for listing in (b'', b'120000 blob oid\texample.py\0', b'100644 blob oid\tunexpected.py\0',
                        b'100644 blob oid\texample.py\0'*2, b'040000 tree oid\texample.py\0'):
            with patch.object(pc, 'files', return_value={'example.py'}), patch.object(pc, 'git', return_value=listing) as git:
                with self.assertRaises(ValueError):
                    pc.committed('revision')
                self.assertEqual(git.call_count, 1)

    def test_only_committed_bytes_are_materialized(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pc, 'ROOT', Path(tmp).resolve()), \
                patch.object(pc, 'files', return_value={'example.py'}), patch.object(pc, 'OPTIONAL', {'extra.json'}):
            file = pc.ROOT/'example.py'
            file.write_bytes(b'a\r\n')
            def read(blob=b'oid blob 2\na\n\n'):
                with patch.object(pc, 'git', side_effect=[b'100644 blob oid\texample.py\0', blob]):
                    return pc.committed('revision')
            self.assertEqual(read(), {'example.py': b'a\n'})
            for blob in (b'oid blob 2\na', b'oid blob 2\na\n\nextra', b'wrong blob 2\na\n\n'):
                with self.assertRaises(ValueError):
                    read(blob)
            file.write_bytes(b'b\n')
            with self.assertRaisesRegex(ValueError, 'local changes'):
                read()
            (pc.ROOT/'extra.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, 'Uncommitted publication'):
                read()

    def test_strict_pending_is_not_a_pass_or_a_broken_command(self):
        doc = dict(schema='codex-030-public-acceptance-v1', official=False, physics_repeated=False,
                   all_public_checks_present=False, unpublished=['07c'])
        data = json.dumps(doc).encode()
        with patch.object(pc, 'run', return_value=data):
            self.assertEqual(pc.summary(pc.ROOT, True), doc)
            with self.assertRaises(ValueError):
                pc.summary(pc.ROOT, False)
        with patch.object(pc, 'run', side_effect=subprocess.CalledProcessError(2, 'acceptance', output=data)):
            self.assertEqual(pc.summary(pc.ROOT, False), doc)
            with self.assertRaises(subprocess.CalledProcessError):
                pc.summary(pc.ROOT, True)
        with patch.object(pc, 'run', side_effect=subprocess.CalledProcessError(1, 'acceptance')):
            with self.assertRaises(subprocess.CalledProcessError):
                pc.summary(pc.ROOT, True)
