from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import wire493 as w


class Entry(unittest.TestCase):
    def call(self,*args,code=0):
        p = subprocess.run([sys.executable,'-B','-I','-S',w.HERE.parents[2]/'scripts/vla_diag_rua.py',*args],
                           stdin=subprocess.DEVNULL,capture_output=True,timeout=45)
        self.assertEqual(p.returncode,code,p.stderr.decode(errors='replace')[-300:])
        return p.stdout

    def test_example(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'raw.json'
            original = w.example()
            text = self.call('example','carry-wire','--text','--out',out)
            self.assertEqual(text.decode().splitlines(),w.text_card(original).splitlines())
            self.assertEqual(json.loads(out.read_bytes()),original)
            self.assertEqual(json.loads(self.call('example','carry-wire')),original)
            self.call('example','carry-wire','--out',out,code=1)
            self.assertEqual(json.loads(out.read_bytes()),original)

    def test_transparency(self):
        with TemporaryDirectory() as tmp:
            a,b = Path(tmp)/'a',Path(tmp)/'b'
            a.write_bytes(bytes(56))
            b.write_bytes(bytes(56))
            args = ['--first','0','--stop','2','--width','2']
            self.call('wire-check',a,a,*args,code=1)
            self.assertEqual(json.loads(self.call('wire-check',a,b,*args,'--require-native'))['identification'],
                             'ambiguous')
            b.write_bytes(bytes(55)+bytes([128]))
            got = self.call('wire-check',a,b,*args,'--require-native',code=1)
            self.assertEqual(json.loads(got),w.api.diagnose(a.read_bytes(),b.read_bytes(),first=0,stop=2,width=2))
            b.write_bytes(bytes(28))
            self.call('wire-check',a,b,*args,code=1)


if __name__=='__main__':
    unittest.main()
