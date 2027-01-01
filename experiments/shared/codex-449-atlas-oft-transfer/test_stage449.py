"""Artificial Linux filesystem negative controls, no packages or model required."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage449 as stage


@unittest.skipUnless(sys.platform=='linux','Linux permission and openat checks')
class Output(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name).resolve()
        self.root = self.parent/'output'
        self.sink = stage.Destination(self.root)
        self.key = 'layer/test/entry'
        self.path = self.root/self.key
        with self.sink(self.key,True) as out:
            out.write(b'abc')
        self.index = {self.key:[3,stage.code.sha(b'abc'),True]}
        marker = patch.object(stage,'INDEX',stage.pin(self.index))
        marker.start()
        self.addCleanup(marker.stop)

    def test_normal_and_drift(self):
        self.assertEqual(stage.readback(self.root,self.index)['bytes'],3)
        self.assertRaises(ValueError,stage.readback,self.root,{})
        self.path.chmod(0o600)
        self.assertRaises(ValueError,stage.readback,self.root,self.index)
        self.path.write_bytes(b'bad')
        self.path.chmod(0o500)
        self.assertRaises(ValueError,stage.readback,self.root,self.index)

    def test_no_overwrite(self):
        self.assertRaises(FileExistsError,stage.Destination,self.root)
        self.assertRaises(FileExistsError,self.sink,self.key,False)
        self.assertEqual(self.path.read_bytes(),b'abc')

    def test_escape(self):
        for key in ('python/../bad','/tmp/bad','layer//bad','wrong/tree','layer/.','layer/c:/x'):
            self.assertRaises(ValueError,self.sink,key,False)
        (self.root/'layer/wrong').symlink_to(self.parent)
        self.assertRaises(OSError,self.sink,'layer/wrong/new',False)
        self.assertFalse((self.parent/'new').exists())
        self.assertRaises(ValueError,stage.readback,self.root,self.index)

    def test_shared(self):
        os.link(self.path,self.parent/'copy')
        self.assertRaises(ValueError,stage.readback,self.root,self.index)

    def test_extra(self):
        (self.root/'extra').mkdir(mode=0o700)
        self.assertRaises(ValueError,stage.readback,self.root,self.index)

    def test_directory_mode(self):
        self.path.parent.chmod(0o755)
        self.assertRaises(ValueError,self.sink,'layer/test/new',False)
        self.assertRaises(ValueError,stage.readback,self.root,self.index)


if __name__=='__main__':
    unittest.main()
