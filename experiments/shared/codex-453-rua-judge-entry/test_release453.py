"""Read archived records only. Do not dispatch policy calls or simulations."""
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
sys.path.insert(0,str(app.SHARED/'codex-452-rua-paired-release'))
import frontier452 as split


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = split.a.design()

    def test_summary(self):
        with patch.object(split.a,'design',return_value=self.data):
            answer = app.release_example()
        self.assertEqual((answer['new_model_calls'],answer['new_physical_trials']),(0,0))
        self.assertIsNone(answer['online_pace'])
        self.assertFalse(answer['certified'])
        self.assertEqual(answer['paired']['correct']['HL'],dict(both=16,only_2b=15,only_8b=16,neither=17,n=64))
        self.assertEqual(answer['paired']['conflict_hold']['only_2b'],30)
        self.assertEqual(answer['segments']['head'],41)
        self.assertEqual(answer['segments']['tail'],87)
        for label,correct,changed in [('2B',31,61),('8B',32,0)]:
            c = answer['outcomes'][label]
            self.assertEqual(c['branch_lookup']['strict'],correct)
            self.assertEqual(c['coherent']['all_four_correct'],0)
            self.assertEqual(c['edges']['statement']['action_flips'],changed)
            self.assertNotIn('correct',c['conflicts'])

    def test_read_only_and_export(self):
        self.assertNotIn('release',app.CLI_HOSTS)
        self.assertRaises(ValueError,app.release_example,Path('unused.zip'))
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'archive.json'
            lines = subprocess.check_output([sys.executable,'-B','-I','-S',str(SCRIPTS/'vla_diag_rua.py'),
                                             'example','release','--text','--out',str(out)],timeout=90)
            self.assertIn(b'high 15/32, low 16/32',lines)
            self.assertIn(b'answer flips 64/64, action flips 0/64',lines)
            self.assertIn(b'hold 30/64 (unscored)',lines)
            raw = out.read_bytes()
            exports = json.loads(raw)
            self.assertEqual(exports['segments']['frontier'],app.RELEASE_SPLIT)
            for name,pin in [('2B',app.RELEASE_SMALL),('8B',app.RELEASE_LARGE)]:
                self.assertEqual(split.pin(exports['reports'][name]),pin)
            with patch.object(split.a,'design',return_value=self.data):
                self.assertRaises(FileExistsError,app.release_example,None,out)
            self.assertEqual(raw,out.read_bytes())

    def test_incomplete_and_tampered(self):
        real = split.a.read
        def cut(path):
            data = real(path)
            if path==split.HERE/'turns.json':
                data.pop(40)
            return data
        def alter(path):
            data = real(path)
            if path==split.a.CROSS/'summary.json':
                data['card']['coherent']['correct'] += 1
            return data
        with patch.object(split.a,'design',return_value=self.data):
            for bad in (cut,alter):
                with patch.object(split.a,'read',bad):
                    self.assertRaises(ValueError,app.release_example)
            for constant in ('RELEASE_SPLIT','RELEASE_SMALL','RELEASE_LARGE'):
                with patch.object(app,constant,'0'*64):
                    self.assertRaises(ValueError,app.release_example)


if __name__=='__main__':
    unittest.main()
