"""End-to-end offline reconstruction, CLI and independent-count negative controls."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import read499 as result
import audit499 as second
from bank499 import ROOT, canonical, digest, sha, unpack
CLI = ROOT/'scripts/vla_diag_rua.py'


def run(*args):
    return subprocess.run([sys.executable,'-B','-I','-S',str(CLI), *args],cwd=ROOT,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE)


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = result.example()

    def test_check(self):
        self.assertEqual(second.audit(self.card),60)
        self.assertIsNone(self.card['policy_score'])
        self.assertEqual(len(self.card['reference_only']),12)
        self.assertTrue(all(x['old'] and not x['updated'] for x in self.card['reference_only']))

    def test_alteration(self):
        for field in ('tick','outcome','cut','table','count'):
            card = deepcopy(self.card)
            first = card['rows'][0]
            if field=='tick':
                first['clock']['first_direct'] += 1
            elif field=='outcome':
                first['updated']['strict'] = not first['updated']['strict']
            elif field=='cut':
                first['before_direct_um'] -= 1
            elif field=='table':
                card['summary']['conditions']['hold10']['both']['low_impact'] += 1
            else:
                card['summary']['paired']['20']['counts']['both'] += 1
            with self.subTest(field=field),self.assertRaises(ValueError):
                second.audit(card)

    def test_mixed(self):
        s = deepcopy(self.card['rows'])
        s[0] = s[1]
        with self.assertRaises(ValueError):
            result.summary(s)
        with self.assertRaises(ValueError):
            result.summary(self.card['rows'][1:])

    def test_example(self):
        p = run('example','revocation','--text')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(p.stdout.decode().splitlines(),result.text_card(self.card).splitlines())
        with TemporaryDirectory() as d:
            f = Path(d)/'new.json'
            p = run('example','revocation','--out',str(f))
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(digest(json.loads(f.read_bytes())),digest(self.card))
            self.assertNotEqual(run('example','revocation','--out',str(f)).returncode,0)

    def test_external(self):
        with TemporaryDirectory() as d:
            f = Path(d)/'sample.json'
            w = unpack(HERE/'pilot.json.gz')['units'][4]['window']
            raw = canonical(w).encode('ascii')
            f.write_bytes(raw)
            args = ['revocation-audit',str(f),'--sha256',sha(raw)]
            p = run(*args)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(json.loads(p.stdout),self.card['rows'][4]['clock'])
            f.write_bytes(raw + b'\n')
            self.assertNotEqual(run(*args).returncode,0)


if __name__ == '__main__':
    unittest.main()
