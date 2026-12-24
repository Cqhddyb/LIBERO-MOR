import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import changes_panel as panel


class Panel(unittest.TestCase):
    def test_preassigned_updates_only(self):
        runs = panel.weights()
        self.assertEqual(list(runs),['zero','A0D0','A0D1'])
        self.assertEqual(len(set(runs.values())),3)
        self.assertEqual(panel.PAIRS,(('zero','A0D0'),('zero','A0D1'),('A0D0','A0D1')))
        with patch.dict(os.environ, DIAG_SNAPSHOT='stale',DIAG_ROUTE='A1'):
            for a in runs:
                e = panel.environment(HERE,a)
                self.assertEqual(e['DIAG_ROUTE'],'A0')
                self.assertEqual(e['DIAG_SHA256'],panel.identity(a)['interface']['revision'])
                if a=='zero':
                    self.assertNotIn('DIAG_SNAPSHOT',e)
                else:
                    self.assertEqual(Path(e['DIAG_SNAPSHOT']),HERE/a/'weights-1200.safetensors')
            with self.assertRaises(ValueError):
                panel.environment(HERE,'A1D1')

    def test_no_duplicate_device_or_unrelated_smoke(self):
        for devices in ([1,1,2],[0,1],[-1,0,1]):
            with self.assertRaises(ValueError):
                panel.preflight(HERE,devices)
        with self.assertRaisesRegex(ValueError,'Wrong bundle'):
            panel.verify_bundle(HERE/'motion_smoke','zero','smoke')

    def test_only_exact_pre_core_failure_can_resume(self):
        import changes_resume as resume
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            old,new = Path(tmp)/'old',Path(tmp)/'new'
            for arm in resume.CARDS:
                (old/'smoke'/arm).mkdir(parents=True)
            (old/'core').mkdir()
            with self.assertRaisesRegex(ValueError,'Unexpected prior work'):
                resume.restore(old,new)
            self.assertFalse(new.exists())
            fresh = Path(tmp)/'fresh'
            for arm in resume.CARDS:
                (fresh/'smoke'/arm).mkdir(parents=True)
            (fresh/'check-zero.log').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'Unrecognized check'):
                resume.restore(fresh,new)
