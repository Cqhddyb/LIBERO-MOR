"""Synthetic bytes only. No upstream imports, interpreter execution or installation."""
from base64 import urlsafe_b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import binary449 as b


def proof(x):
    return 'sha256='+urlsafe_b64encode(sha256(x).digest()).decode().rstrip('=')


def identity(p):
    blob = p.read_bytes()
    return dict(bytes=len(blob),sha256=sha256(blob).hexdigest())


class Binary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.whl = self.root/'pkg-1.0-py3-none-any.whl'

    def build(self, variant=''):
        source = {'pkg-1.0.dist-info/METADATA':b'meta', 'pkg/ok.py':b'raise AssertionError()',
                  'pkg/vendor/sub-1.dist-info/METADATA':b'vendored'}
        rows = [f'{k},{proof(v)},{len(v)}\n' for k,v in source.items()]
        key = 'pkg-1.0.dist-info/RECORD'
        if variant=='missing':
            rows.pop()
        if variant=='repeat':
            rows.append(rows[0])
        if variant=='corrupt':
            source['pkg/vendor/sub-1.dist-info/METADATA'] = b'changed!'
        source[key] = (''.join(rows)+key+',,\n').encode()
        with zipfile.ZipFile(self.whl,'w') as z:
            for name,data in source.items():
                z.writestr(name,data)
        return dict(**identity(self.whl),metadata=sha256(b'meta').hexdigest())

    def test_inventory(self):
        self.assertEqual(len(b.inputs()),62)
        item = self.build()
        files = b.Files()
        self.assertEqual(b.wheel(self.whl,item,files),item['bytes'])
        self.assertEqual(files.describe()['files'],4)
        self.assertIn('layer/pkg/vendor/sub-1.dist-info/METADATA',files.index)

    def test_record(self):
        for variant in ('missing','repeat','corrupt'):
            with self.subTest(variant=variant):
                self.assertRaisesRegex(ValueError,'RECORD',b.wheel,self.whl,self.build(variant),b.Files())

    def test_bad_archive_and_metadata(self):
        item = self.build()
        for key in ('bytes','sha256','metadata'):
            self.assertRaises(ValueError,b.wheel,self.whl,dict(item,**{key:0}),b.Files())

    def test_invalid_member(self):
        for path in ('/abs','x//y','../z','d:/file','x\\y','./a','b/..',''):
            self.assertRaises(ValueError,b.Files().add,path,BytesIO(),0,0)
        for size in (0,2):
            self.assertRaises(ValueError,b.Files().add,'x',BytesIO(b'x'),size,0)
        self.assertRaises(ValueError,b.Files().add,'x',BytesIO(b'x'),1,0,[proof(b'x'),'2'])

    def test_duplicate_member(self):
        self.build()
        with warnings.catch_warnings(),zipfile.ZipFile(self.whl,'a') as z:
            warnings.simplefilter('ignore',UserWarning)
            z.writestr('pkg/ok.py',b'')
            self.assertRaises(ValueError,b.archive_paths,z,self.whl.name)

    def test_overlay(self):
        calls = []
        fs = b.Files(lambda n,x:calls.append((n,x)) or BytesIO())
        name = 'layer/nvidia/__init__.py'
        for _ in range(13):
            fs.add(name,BytesIO(),0,0)
        self.assertEqual(fs.shared,12)
        self.assertEqual(calls,[(name,False)])
        self.assertRaises(ValueError,fs.add,name,BytesIO(b'x'),1,0)
        self.assertRaises(ValueError,fs.add,name,BytesIO(),0,0o100)
        fs.add('layer/pkg',BytesIO(),0,0)
        self.assertRaises(ValueError,fs.add,'layer/pkg',BytesIO(),0,0)

    def test_interpreter_escape(self):
        path = self.root/'fake.tar.gz'
        for name,target,kind in [('python/bin/python','/usr/bin/python',tarfile.SYMTYPE),
                                 ('python/a','../bin/x',tarfile.SYMTYPE),
                                 ('python/b','a',tarfile.LNKTYPE),('python/../outside','',tarfile.REGTYPE)]:
            with tarfile.open(path,'w:gz') as tar:
                m = tarfile.TarInfo(name)
                m.type,m.linkname = kind,target
                tar.addfile(m)
            with patch.object(b,'PYTHON',dict(artifact=path.name,**identity(path))):
                self.assertRaisesRegex(ValueError,'external alias|bad interpreter path|unexpected tar',
                                       b.interpreter,path,b.Files())


if __name__=='__main__':
    unittest.main()
