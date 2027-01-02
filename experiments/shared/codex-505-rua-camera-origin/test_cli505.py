from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE=Path(__file__).resolve().parent
SCRIPTS=HERE.parents[2]/'scripts'
PIN='89309108db1742958b5642eabf765663f2d05d9e18b034f7ad4087d7b4430ab9'
SEALS={'valid':'859e7fb79b11163cd65a260336735b94cc204f39df9436e61a478c6f114d05d6',
       'wrong':'7c40c165f73c71b19c124177f4ee7fb7783d1bea615ed7d2143803e0ea13078b'}


class Cli(unittest.TestCase):
    def test_both_entrypoints(self):
        self.assertEqual(sha256((HERE/'registry.json').read_bytes()).hexdigest(),PIN)
        for name,seal in SEALS.items():
            args=[str(HERE/'registry.json'),PIN,str(HERE/(name+'.json')),seal,'--require-clean']
            reports=[]
            for base in [[str(SCRIPTS/'vla_diag_rua.py'),'camera-origin-audit'],
                         [str(SCRIPTS/'vla_diag_rua_camera_origin.py')]]:
                result=subprocess.run([sys.executable,'-B','-I','-S',*base,*args],capture_output=True)
                self.assertEqual(result.returncode,0 if name=='valid' else 2,result.stderr)
                reports.append(json.loads(result.stdout))
            self.assertEqual(*reports)
            self.assertEqual(reports[0]['eligible'],name=='valid')
            self.assertEqual(reports[0]['same_content_wrong_origin'],int(name=='wrong'))
            self.assertEqual(reports[0]['different_content'],0)

    def test_invalid_seal_is_not_an_ordinary_rejection(self):
        command=[sys.executable,'-B','-I','-S',str(SCRIPTS/'vla_diag_rua_camera_origin.py'),
                 str(HERE/'registry.json'),PIN,str(HERE/'valid.json'),SEALS['wrong'],'--require-clean']
        result=subprocess.run(command,capture_output=True)
        self.assertEqual(result.returncode,1)
        self.assertIn(b'changed evidence',result.stderr)
        self.assertEqual(result.stdout,b'')
