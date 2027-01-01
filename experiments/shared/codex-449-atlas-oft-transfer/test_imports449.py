"""Offline synthetic rejection cases for the native import boundary."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import imports449 as probe


class Controls(unittest.TestCase):
    def setUp(self):
        self.root = Path.cwd().resolve()

    def test_no_secrets(self):
        env = probe.environment(self.root)
        self.assertFalse({'HF_TOKEN','PYTHONPATH','LD_PRELOAD','SSH_AUTH_SOCK'} & env.keys())
        self.assertEqual(env['CUDA_VISIBLE_DEVICES'],'')
        self.assertEqual(env['HF_HUB_OFFLINE'],'1')
        self.assertEqual(env['USE_TF'],'0')

    def test_block_files(self):
        for k in ('snapshot/config.json','other/name.pt','other/hi.safetensors','.ssh/config','early.pth'):
            self.assertRaises(PermissionError,probe.restricted,'open',(str(self.root/k),),self.root)
        probe.restricted('open',(str(self.root/'pkg/a.py'),),self.root)

    def test_process_network(self):
        for name in ('socket.connect','socket.getaddrinfo','socket.sendto','os.system','os.exec'):
            self.assertRaises(PermissionError,probe.restricted,name,(),self.root)
        self.assertRaises(ValueError,probe.restricted,'subprocess.Popen',('python',['python']),self.root)

    def test_no_metadata_patch(self):
        obj = probe.FrozenMetadata('example')
        self.assertRaises(ValueError,setattr,obj,'version',lambda name:'1.0')

    def test_path_types(self):
        for same in (self.root,str(self.root)):
            self.assertEqual(probe.exact([same],self.root),type(same).__name__)
        for other in ([],[self.root,self.root],[self.root/'other'],[str(self.root)+'/'],[str(self.root)+'/./']):
            self.assertRaises(ValueError,probe.exact,other,self.root)

    def test_shadow(self):
        for paths in ([],[str(self.root/'other')],[str(self.root/'experiments'),str(self.root/'other')]):
            with patch.object(probe.importlib.util,'find_spec',return_value=SimpleNamespace(submodule_search_locations=paths)):
                self.assertRaises(ValueError,probe.routes,self.root,self.root/'transformers')


    def test_appended_not_prepended(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            vendor = root/'setuptools/_vendor'
            vendor.mkdir(parents=True)
            mods = {'setuptools':SimpleNamespace(__file__=str(root/'setuptools/__init__.py'))}
            initial = ('p',)
            def check(*args):
                return probe.check_tail(initial,args,mods,root,root)
            self.assertEqual(check('p'),[])
            self.assertEqual(check('p',str(vendor)),['setuptools_vendor'])
            self.assertRaises(ValueError,check,str(vendor),'p')
            self.assertRaises(ValueError,check,'p',str(vendor),str(vendor))
            mods.clear()
            self.assertRaises(ValueError,check,'p',str(vendor))

    def test_temporary_injection(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            extra = home/'tmp1'
            extra.mkdir()
            key = 'torch.distributed.nn.jit.instantiator'
            name = '_remote_module_non_scriptable'
            script = extra/(name+'.py')
            script.write_bytes(b'x'*2355)
            mods = {key:SimpleNamespace(__file__=home/'torch/distributed/nn/jit/instantiator.py',
                                       INSTANTIATED_TEMPLATE_DIR_PATH=str(extra)),name:SimpleNamespace(__file__=script)}
            args = ((),[str(extra)],mods,home,home)
            self.assertRaisesRegex(ValueError,'JIT source',probe.check_tail,*args)
            with patch.object(probe,'DERIVED',probe.hashlib.sha256(script.read_bytes()).hexdigest()):
                self.assertEqual(probe.check_tail(*args),['torch_template'])
                (extra/'second.py').touch()
                self.assertRaises(ValueError,probe.check_tail,*args)


if __name__=='__main__':
    unittest.main()
