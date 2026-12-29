"""Synthetic disconnected recordings, not measured policies or actuators."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import channels as cli
import vla_diag_rua_axis_codec as split


def sample(folder,mode):
    tape = np.linspace(-1,1,1960,dtype='<f4').reshape(280,7)
    tape[121,2] = -0.
    tape[129,6] = -0.
    np.save(folder/'requested.npy',tape,allow_pickle=False)
    for arm in cli.ARMS:
        y = tape.copy()
        if arm in split.AXES:
            y = split.transform(tape,arm,mode)
        if arm=='both':
            y[120:] = split.codec.transport(tape[120:],mode)
        for name in ('decoded','applied'):
            np.save(folder/(arm+'_'+name+'.npy'),y,allow_pickle=False)


class Logs(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        sample(self.folder,'q127')

    def test_wrong_mode(self):
        external = cli.measure(self.folder,'q127')['external']
        self.assertTrue(external['all_match'])
        self.assertIsNone(external['physical_score'])
        self.assertEqual(external['distinguishable_tapes'],4)
        self.assertFalse(cli.measure(self.folder,'q7')['external']['all_match'])

    def test_corrected_later_does_not_erase_error(self):
        path = self.folder/'rot_decoded.npy'
        tape = np.load(path,allow_pickle=False)
        tape[129,6] = 0.
        np.save(path,tape,allow_pickle=False)
        m = cli.measure(self.folder,'q127')['external']['arms']['rot']
        self.assertFalse(m['match'])
        self.assertIsNone(m['checks']['expected_to_applied']['first'])
        self.assertEqual(m['checks']['expected_to_decoded']['signed_zero'],1)
        self.assertEqual(m['checks']['decoded_to_applied']['first'],dict(tick=130,channel=7))

    def test_missing_aliased_or_appended(self):
        a = self.folder/'xyz_decoded.npy'
        b = self.folder/'xyz_applied.npy'
        a.unlink()
        with self.assertRaises(ValueError):
            cli.logs(self.folder)
        a.hardlink_to(b)
        with self.assertRaises(ValueError):
            cli.logs(self.folder)
        a.unlink()
        a.write_bytes(b.read_bytes()+b'!')
        with self.assertRaises(ValueError):
            cli.logs(self.folder)

    def test_nonfinite_or_truncated(self):
        p = self.folder/'both_applied.npy'
        tape = np.load(p,allow_pickle=False)
        for bad in (tape[:-1],tape.astype('d'),tape+np.inf):
            np.save(p,bad,allow_pickle=False)
            with self.assertRaises(ValueError):
                cli.measure(self.folder,'q127')


if __name__=='__main__':
    unittest.main()
