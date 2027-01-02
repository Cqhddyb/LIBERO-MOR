"""End-to-end test of the evaluator kit without starting simulation, policy workers, or hardware."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
APP = HERE.parents[2]/'scripts/vla_diag_rua.py'
sys.path.insert(0,str(HERE))
from check488 import j, KIT, CARD


def call(*args, app=APP, ok=True):
    out = subprocess.run([sys.executable,'-B','-I','-S',str(app),*map(str,args)],capture_output=True,
                         text=True,timeout=90)
    if ok != (out.returncode==0):
        raise AssertionError(out.stderr)
    return out.stdout


class Entry(unittest.TestCase):
    def test_example(self):
        with TemporaryDirectory() as directory:
            target = Path(directory)/'example.json'
            out = call('example','request-judge','--text','--out',target)
            self.assertEqual(j.stamp(j.read(target)),CARD)
            self.assertEqual(out,j.text_card(j.read(target))+'\n')
            call('example','request-judge','--out',target,ok=False)
            self.assertEqual(json.loads(call('example','request-judge')), j.read(target))
            call('example','request-judge','--pairs-zip',target,ok=False)
            call('list','request-judge',ok=False)

    def test_adapter(self):
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            path,ans,report = (tmp/(name+'.json') for name in ('kit','answers','report'))
            meta = json.loads(call('judge-export','--out',path))
            self.assertEqual(meta['kit_sha256'],KIT)
            self.assertTrue(meta['evaluator_only'])
            call('judge-export','--out',path,ok=False)
            args = call(path,ans,'--pin',KIT,app=HERE/'adapter488.py').split()
            self.assertEqual(args[3],'fa1f9e6769d8ed7daa1537d2f4763b35266f9e85a548b097056c9cb65cbc8b12')
            cmd = ['judge-score','--ledger',ans,*args]
            call(*cmd[:-1],'0'*64,'--out',report,ok=False)
            self.assertFalse(report.exists())
            text = call(*cmd,'--out',report,'--text')
            doc = j.read(report)
            self.assertEqual(j.stamp(doc),'59ef135cb39cb3fe8b3383a43983e9b49ec42cdf0059e3dfa0c02d66e6a6a9cc')
            self.assertEqual(text,j.text_card(doc)+'\n')
            self.assertTrue(doc['judges']['submitted']['matches_fixtures'])
            self.assertFalse(doc['example'])
            call(*cmd,'--out',report,ok=False)
            self.assertEqual(j.read(report),doc)
