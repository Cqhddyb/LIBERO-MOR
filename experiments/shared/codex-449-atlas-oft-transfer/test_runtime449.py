"""Only package metadata and in-memory fixtures. No upstream imports or GPU."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import runtime449 as r


class Target(unittest.TestCase):
    def setUp(self):
        self.spec = r.locked()
        self.deps = self.spec['dependencies']

    def test_profile(self):
        self.assertEqual(r.validate(self.spec),dict(distributions=62,active_edges=80,fork_requirements=12))
        self.assertNotIn('transformers',self.deps)

    def test_missing_transitive(self):
        del self.deps['nvidia-nccl-cu12']
        self.assertRaisesRegex(ValueError,'missing requirement',r.validate,self.spec)

    def test_no_competing_distribution(self):
        self.deps['transformers'] = dict(version='4.40.1')
        self.assertRaisesRegex(ValueError,'competing',r.validate,self.spec)

    def test_markers_not_host(self):
        self.deps['torch']['requires'].append('numpy; sys_platform=="win32"')
        self.assertRaisesRegex(ValueError,'inactive',r.validate,self.spec)

    def test_incompatible(self):
        self.deps['huggingface-hub']['version'] = '1.33.0'
        self.assertRaisesRegex(ValueError,'unsatisfied',r.validate,self.spec)

    def test_not_windows(self):
        self.deps['torch']['filename'] = 'torch-2.7.1+cu128-cp310-cp310-win_amd64.whl'
        self.assertRaisesRegex(ValueError,'target mismatch',r.validate,self.spec)

    def test_untrusted_host(self):
        self.deps['numpy']['url'] = 'https://not-an-index.invalid/'+self.deps['numpy']['filename']
        self.assertRaisesRegex(ValueError,'origin',r.validate,self.spec)

    def test_no_unverified_siblings_of_fork(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            repo,fork = folder/'oft',folder/'src'/'transformers'
            for p in (repo/'experiments/robot/openvla_utils.py',repo/'experiments/robot/robot_utils.py',
                      repo/'prismatic/__init__.py',fork/'__init__.py'):
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_text('raise RuntimeError()')
            r.source_routes(repo,fork)
            (fork.parent/'experiments.py').touch()
            self.assertRaisesRegex(ValueError,'source root',r.source_routes,repo,fork)

    def test_layer_marked_as_metadata_only(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            self.assertRaisesRegex(ValueError,'incomplete',r.check_layer,self.spec,folder)
            meta = b'Name: example\nVersion: 1.0\n\n'
            spec = dict(target=self.spec['target'],dependencies=dict(example=dict(version='1.0',
                metadata=r.sha(meta),python='',requires=[],filename='example-1.0-py3-none-any.whl')))
            d = folder/'example-1.0.dist-info'
            d.mkdir()
            (d/'METADATA').write_bytes(meta)
            self.assertEqual(r.check_layer(spec,folder),1)
            (folder/'transformers').mkdir()
            self.assertRaisesRegex(ValueError,'competing',r.check_layer,spec,folder)

    def test_vendored_metadata_is_not_a_second_root(self):
        from io import BytesIO
        from zipfile import ZipInfo
        main = 'pkg-1.0.dist-info/METADATA'
        for extra in (None,'other-1.0.dist-info/METADATA','../bad','/bad','pkg/../hidden','link'):
            with ZipFile(BytesIO(),'w') as z:
                z.writestr(main,b'root')
                z.writestr('pkg/_vendor/other-1.0.dist-info/METADATA',b'nested')
                if extra:
                    i = ZipInfo(extra)
                    if extra=='link':
                        i.external_attr = 0o120777<<16
                    z.writestr(i,b'wrong')
                    self.assertRaises(ValueError,r.archive_paths,z,'pkg-1.0-py3-none-any.whl')
                else:
                    self.assertEqual(r.archive_paths(z,'pkg-1.0-py3-none-any.whl').filename,main)
                    self.assertRaises(ValueError,r.archive_paths,z,'other-1.0-py3-none-any.whl')

    def test_wheel_read_without_execution(self):
        fake = b'Name: example\nVersion: 1.0\nRequires-Dist: numpy>=1\n\n'
        with TemporaryDirectory() as tmp:
            wheel = Path(tmp).resolve()/'example-1.0-py3-none-any.whl'
            with ZipFile(wheel,'w') as z:
                z.writestr('example-1.0.dist-info/METADATA',fake)
                z.writestr('example/__init__.py',b'raise RuntimeError()')
            item = dict(filename=wheel.name,bytes=wheel.stat().st_size,sha256=r.sha(wheel.read_bytes()),
                        metadata=r.sha(fake),python='',version='1.0',requires=['numpy>=1'])
            raw = r.wheel_metadata(wheel,item)
            r.metadata('example',item,raw,self.spec['target'])
            self.assertRaises(ValueError,r.metadata,'example',dict(item,requires=[]),raw,self.spec['target'])
            self.assertRaises(ValueError,r.wheel_metadata,wheel,dict(item,sha256='0'*64))
            self.assertRaises(ValueError,r.inspect,self.spec,wheel.parent,True)


if __name__=='__main__':
    unittest.main()
