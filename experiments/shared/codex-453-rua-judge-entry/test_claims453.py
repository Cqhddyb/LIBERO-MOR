"""Verify archived judgments; never run a policy or issue a request."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[3]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua as app
import vla_diag_rua_claim_gate as gate


class Claims(unittest.TestCase):
    def test_frozen_projection(self):
        d = app.claim_example()
        self.assertEqual((d['requests'],d['same_question']),(32,10))
        self.assertIsNone(d['participant_score'])
        self.assertFalse(d['certified'])
        for label,measured,reported,confirmed,fp,fn in [('2B',12,32,12,20,0),('8B',15,5,4,1,11)]:
            r = d['strict'][label]
            self.assertEqual(r['physical']['count'],measured)
            c = r['claims']
            self.assertEqual(c['done']['count'],reported)
            self.assertEqual(c['verified_done']['count'],confirmed)
            self.assertEqual(c['false_among_done'],gate.rate(fp,reported))
            self.assertEqual(c['failed_among_positive'],gate.rate(fn,measured))

    def test_command_and_output(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)/'out.json'
            message = subprocess.check_output([sys.executable,'-B','-I','-S',str(SCRIPTS/'vla_diag_rua.py'),
                                               'example','claims','--text','--out',str(out)],timeout=60)
            self.assertIn(b'false / DONE 1/5',message)
            self.assertEqual(gate.pin(json.loads(out.read_bytes())),app.CLAIM_REPORT)
            with self.assertRaises(FileExistsError):
                app.claim_example(output=out)
            self.assertEqual(gate.pin(json.loads(out.read_bytes())),app.CLAIM_REPORT)

    def test_refuse_tamper_and_missing(self):
        real = gate.load
        def edit(p):
            v = real(p)
            if p.name=='transfer-records.json':
                v.pop()
            return v
        with patch.object(gate,'load',edit):
            self.assertRaises(ValueError,app.claim_example)
        with patch.object(app,'CLAIM_REPORT','f'*64):
            self.assertRaises(ValueError,app.claim_example)

    def test_read_only(self):
        self.assertNotIn('claims',app.CLI_HOSTS)
        self.assertRaises(ValueError,app.claim_example,Path('unused.zip'))


if __name__=='__main__':
    unittest.main()
