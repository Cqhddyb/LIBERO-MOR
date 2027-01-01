"""Test the metadata-only boundary without third-party imports."""
from base64 import b64encode
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dynamic449 as d
import snapshot449 as snapshot


class Dynamic(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root/'projection'
        self.payload = {n:b64encode(n.encode()) for n in d.INPUTS}
        self.files = {n:[len(n),d.sha(n.encode())] for n in d.INPUTS}

    def tearDown(self):
        if self.folder.is_dir():
            for p in self.folder.iterdir():
                p.chmod(0o600)

    def test_metadata_only(self):
        files = snapshot.manifest()['files']
        self.assertEqual(len(d.INPUTS),12)
        self.assertTrue(d.INPUTS<=set(files))
        self.assertTrue(all(n.endswith(('.model','.py','.json')) and files[n][0]<2000000 for n in d.INPUTS))
        self.assertEqual({n for n in d.INPUTS if n.endswith('.py')},set(d.CLASSES.values()))
        d.project(self.folder,self.payload,self.files)
        self.assertRaises(FileExistsError,d.project,self.folder,self.payload,self.files)

    def test_tampering(self):
        altered = dict(self.payload)
        altered['modeling_prismatic.py'] = b64encode(b'changed')
        self.assertRaises(ValueError,d.project,self.folder,altered,self.files)

    def test_forbidden_files(self):
        for name in ('../x','model.safetensors','action_head.pt','extra.py'):
            self.assertRaises(ValueError,d.project,self.folder,dict(self.payload,**{name:b'eA=='}),self.files)
            self.assertFalse(self.folder.exists())

    def test_cache(self):
        d.project(self.folder,self.payload,self.files)
        cache = self.root/'cache'
        sub = cache/'transformers_modules'/self.folder.name
        sub.mkdir(parents=True)
        for p in (cache,sub.parent,sub):
            (p/'__init__.py').touch()
        for name in d.CLASSES.values():
            (sub/name).write_bytes(name.encode())
        self.assertEqual(d.cache_files(cache,self.folder,self.files),sub)
        (cache/'__init__.py').write_bytes(b'not empty')
        self.assertRaises(ValueError,d.cache_files,cache,self.folder,self.files)
        (cache/'__init__.py').write_bytes(b'')
        (sub/'processor.py').touch()
        self.assertRaises(ValueError,d.cache_files,cache,self.folder,self.files)


if __name__=='__main__':
    unittest.main()
