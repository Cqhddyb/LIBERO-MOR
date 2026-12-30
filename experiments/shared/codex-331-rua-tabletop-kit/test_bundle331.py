"""Use temporary kit copies; never edit a registered source file or call a participant."""
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bundle331 as kit
from bundle331 import v


class PortableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = kit.sources()
        cls.raw = kit.pack(cls.data)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'another directory'
        with kit.ZipFile(kit.BytesIO(self.raw)) as z:
            z.extractall(self.root)

    def test_stable_order_and_clean_copy(self):
        self.assertEqual(kit.pack(dict(reversed(self.data.items()))),self.raw)
        self.assertEqual(v.check_tree(self.root),len(self.data)-len(v.EXTRAS))
        self.assertIn(b'Synthetic exchange',kit.invoke(self.root,'exercise'))

    def test_path_and_source_rejections(self):
        for bad in ('../member.py','scripts/../member.py','scripts\\foo.py','/tmp/test',
                    'D:/member.py','scripts/vla_diag_stub.py.exe','assets/demo.jpg','weights.bin'):
            self.assertFalse(v.allowed(bad))
            with self.assertRaises(ValueError):
                kit.pack({bad:b''})
        with self.assertRaises(ValueError):
            json.loads('{"name":0,"name":1}',object_pairs_hook=v.unique)
        with self.assertRaises(ValueError):
            v.manifest(self.data['sources.json']+b' ')
        (self.root/'scripts'/'unlisted.py').write_bytes(b'')
        kit.invoke(self.root,'exercise',ok=False)

    def test_links_rejected(self):
        name = 'THIRD_PARTY_NOTICES.md'
        original = self.root/name
        copy = self.root.parent/name
        copy.write_bytes(original.read_bytes())
        original.unlink()
        try:
            original.symlink_to(copy)
        except OSError:
            # Some Windows accounts cannot create symbolic links. Exercise the same mode guard.
            import stat
            from unittest.mock import patch
            with patch.object(Path,'lstat',return_value=type('link',(),{'st_mode':stat.S_IFLNK})()):
                with self.assertRaisesRegex(ValueError,'reparse'):
                    v.read(self.root,name)
        else:
            with self.assertRaisesRegex(ValueError,'reparse'):
                v.read(self.root,name)

    def test_missing_truncated_or_changed(self):
        for name in (v.AUDIT+'/controls.json',v.SMALL+'/pilot/ledger.json.gz',
                     v.LARGE+'/paired.svg','scripts/vla_diag_rua_tabletop_audit.py'):
            p = self.root/name
            raw = self.data[name]
            p.unlink()
            kit.invoke(self.root,'exercise',ok=False)
            p.write_bytes(raw[:-1])
            kit.invoke(self.root,'exercise',ok=False)
            p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
            kit.invoke(self.root,'exercise',ok=False)
            p.write_bytes(raw)
        self.assertEqual(v.check_tree(self.root),len(self.data)-len(v.EXTRAS))

    def test_external_ledgers(self):
        d = self.root.parent
        for profile in (v.SMALL,v.LARGE):
            folder = self.root/profile/'pilot'
            ref = json.loads((folder/'card.json').read_bytes())['participant']
            receipt = json.loads(gzip.decompress((folder/'receipt.json.gz').read_bytes()))
            path = d/'input.gz'
            path.write_bytes((folder/'ledger.json.gz').read_bytes())
            args = ['participant','--ledger',path,'--plan',receipt['plan'],'--seal',receipt['ledger']]
            report = kit.invoke(self.root,*args,'--json')
            self.assertEqual(json.loads(report),ref)
            saved = d/'result.json'
            saved.write_bytes(report)
            kit.invoke(self.root,*args,'--verify',saved)
            saved.write_text('{}')
            kit.invoke(self.root,*args,'--verify',saved,ok=False)
            for idx in (4,6):
                changed = args.copy()
                changed[idx] = '0'*64
                kit.invoke(self.root,*changed,ok=False)
            path.write_bytes(path.read_bytes()[:-6])
            kit.invoke(self.root,*args,ok=False)

    def test_release_digest(self):
        info = json.loads((kit.HERE/'archive.json').read_bytes())
        self.assertEqual(info,dict(files=len(self.data),bytes=len(self.raw),sha256=v.sha(self.raw),
                                   inventory_sha256=v.SOURCES))
        path = self.root.parent/'damaged.zip'
        path.write_bytes(self.raw[:-1]+bytes([self.raw[-1]^1]))
        with self.assertRaisesRegex(ValueError,'archive differs'):
            kit.build(path,True)


if __name__=='__main__':
    unittest.main()
