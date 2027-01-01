from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import snapshot449 as s


class TestSnapshot(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        (self.d/'sub').mkdir()
        self.path = self.d/'sub'/'example'
        self.path.write_bytes(b'123')
        self.files = {'sub/example':[3,hashlib.sha256(b'123').hexdigest()]}

    def test_metadata_claim_only(self):
        self.assertEqual(s.verify(None)['checked_payloads'],0)
        self.assertEqual(s.verify(None)['matches_007'],8)

    def test_wrong_bytes_and_length(self):
        s.inspect_tree(self.d,self.files)
        for bad in (b'234',b'12'):
            self.path.write_bytes(bad)
            self.assertRaises(ValueError,s.inspect_tree,self.d,self.files)

    def test_incomplete_or_modified(self):
        self.assertRaises(ValueError,s.inspect_tree,self.d,dict(self.files,missing=[0,'']))
        (self.d/'local-backup').write_bytes(b'')
        self.assertRaises(ValueError,s.inspect_tree,self.d,self.files)

    def test_hard_link(self):
        (self.d/'alias').hardlink_to(self.path)
        self.assertRaises(ValueError,s.inspect_tree,self.d,dict(self.files,alias=self.files['sub/example']))

    def test_no_stats(self):
        (self.d/'dataset_statistics.json').write_bytes(b'{}')
        bad = dict(self.files,**{'dataset_statistics.json':[2,hashlib.sha256(b'{}').hexdigest()]})
        self.assertRaises(ValueError,s.inspect_tree,self.d,bad)


if __name__=='__main__':
    unittest.main()
