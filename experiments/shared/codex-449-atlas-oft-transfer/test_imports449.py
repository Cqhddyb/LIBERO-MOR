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

    def test_shadow(self):
        for paths in ([],[str(self.root/'other')],[str(self.root/'experiments'),str(self.root/'other')]):
            with patch.object(probe.importlib.util,'find_spec',return_value=SimpleNamespace(submodule_search_locations=paths)):
                self.assertRaises(ValueError,probe.routes,self.root,self.root/'transformers')


if __name__=='__main__':
    unittest.main()
