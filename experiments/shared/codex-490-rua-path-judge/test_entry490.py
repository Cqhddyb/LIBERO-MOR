"""Two incompatible evaluator kits, same CLI. No user code in the scoring process."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
APP = HERE.parents[2]/'scripts/vla_diag_rua.py'
sys.path.insert(0,str(HERE))
from test490 import KIT, EXAMPLE, ACTOR, SEAL, REPORT, j


def call(*args,app=APP,ok=True):
    out = subprocess.run([sys.executable,'-B','-I','-S',str(app),*map(str,args)],capture_output=True,text=True,timeout=90)
    if (out.returncode==0)!=ok:
        raise AssertionError(out.stderr)
    return out.stdout


class Entry(unittest.TestCase):
    def test_motion(self):
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            kit,ledger,report = [tmp/(k+'.json') for k in ('q','a','r')]
            export = ('judge-export','--motion','--out',kit)
            meta = json.loads(call(*export))
            self.assertEqual(meta['kit_sha256'],KIT)
            self.assertTrue(meta['evaluator_only'])
            self.assertEqual(meta['paths'],14)
            call(*export,ok=False)
            call(kit,ledger,'--pin','1'*64,app=HERE/'adapter490.py',ok=False)
            self.assertFalse(ledger.exists())
            args = call(kit,ledger,'--pin',KIT,app=HERE/'adapter490.py').split()
            self.assertEqual(args,['--actor',ACTOR,'--seal',SEAL])
            score = ['judge-score','--ledger',ledger,*args,'--out',report]
            call(*score,ok=False)  # motion answers cannot be scored as static fixtures
            self.assertFalse(report.exists())
            text = call(*score,'--motion','--text')
            check = j.read(report)
            self.assertEqual(text,j.text_card(check)+'\n')
            self.assertEqual(j.stamp(check),REPORT)
            call(*score,'--motion',ok=False)
            self.assertEqual(j.read(report),check)

    def test_static(self):
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            kit,ledger = tmp/'static.json',tmp/'a.json'
            pin = json.loads(call('judge-export','--out',kit))['kit_sha256']
            self.assertEqual(pin,'b393b88b4928ca9ea9e90074125ddcca5120a1cff8083364c70c417faac46d31')
            args = call(kit,ledger,'--pin',pin,app=HERE.parent/'codex-488-rua-request-judge/adapter488.py').split()
            call('judge-score','--ledger',ledger,*args,'--motion',ok=False)

    def test_examples(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'example.json'
            text = call('example','path-judge','--text','--out',path)
            full = j.read(path)
            self.assertEqual(j.stamp(full),EXAMPLE)
            self.assertEqual(text,j.text_card(full)+'\n')
            for result in full['judges'].values():
                del result['paths']
            self.assertEqual(dict(full,full_card_sha256=EXAMPLE),j.read(HERE/'summary.json'))
            call('example','path-judge','--pairs-zip',path,ok=False)
            call('list','path-judge',ok=False)


if __name__=='__main__':
    unittest.main()
