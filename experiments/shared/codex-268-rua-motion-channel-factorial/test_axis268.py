"""Offline synthetic OSC checks, including roles of the non-edited axes and replay locks."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run268 as r
from run268 import api,split


class Channels(unittest.TestCase):
    def test_inventory(self):
        jobs,rows = r.registry()
        self.assertEqual((len(jobs),len(rows)),(504,126))
        for i,row in enumerate(rows):
            batch = jobs[i*4:i*4+4]
            self.assertTrue(all(j['slot']==row['slot'] and j['parent']==row['parent'] for j in batch))
            self.assertEqual([(j['axis'],j['mode']) for j in batch],
                             [('xyz','q127'),('rot','q127'),('xyz','q7'),('rot','q7')])
        before = r.order('pilot',None)['ids']
        after = r.order('rest','f'*64)['ids']
        self.assertEqual((len(before),len(after)),(8,496))
        self.assertEqual(before+after,list(range(504)))
        for pair in [('pilot','a'*64),('rest',None),('pilot2',None),('rest','0')]:
            with self.assertRaises(ValueError):
                r.order(*pair)

    def test_recompose(self):
        raw = np.random.default_rng(23).uniform(-1,1,(280,7)).astype('<f4')
        raw[120:124,2] = -0.
        raw[122:,6] = -0.
        for mode in r.plan.MODES:
            xyz,rot = [split.transform(raw,k,mode) for k in r.plan.AXES]
            split.verify(raw,xyz,'xyz',mode)
            split.verify(raw,rot,'rot',mode)
            self.assertEqual(xyz[:,3:].tobytes(),raw[:,3:].tobytes())
            self.assertEqual(rot[:,:3].tobytes(),raw[:,:3].tobytes())
            self.assertEqual(np.column_stack((xyz[:,:3],rot[:,3:])).tobytes(),api.transform(raw,mode).tobytes())

    def test_signed_zero_and_early_change(self):
        raw = np.zeros((280,7),dtype='<f4')
        raw[120,0] = -0.
        raw[124,0] = 0.5
        x = split.transform(raw,'xyz','q7')
        bits = split.verify(raw,x,'xyz','q7')
        self.assertEqual((bits['first_wire'],bits['first'],bits['signed_zero']),(121,125,1))
        self.assertEqual(x[124,0],np.float32(4/7))
        for i,k in [(119,1),(120,0),(120,4),(200,6)]:
            bad = x.copy()
            bad[i,k] = -0.
            with self.assertRaises(ValueError):
                split.verify(raw,bad,'xyz','q7')

    def test_drift(self):
        raw = np.zeros((280,7),dtype='<f4')
        for bad in (raw[:-1],raw.astype('d'),raw+2,raw+np.nan):
            with self.assertRaises(ValueError):
                split.transform(bad,'rot','q127')
        for a,m in [('grip','q127'),('xyz','f32')]:
            with self.assertRaises(ValueError):
                split.transform(raw,a,m)
        with self.assertRaises(ValueError):
            r.prepare(raw,r.entry(0)[0])


class SimulatedReceipts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        if not hasattr(os,'getuid'):
            # The live source is POSIX only. This fixture has no simulator or private inputs.
            uid = patch.object(os,'getuid',return_value=self.root.stat().st_uid,create=True)
            uid.start()
            self.addCleanup(uid.stop)
        raw = np.random.default_rng(61).uniform(-1,1,(280,7)).astype('<f4')
        states = [r.sha(x.tobytes()) for x in raw]
        row = dict(parent='parent',source='tbd',slot=0,proof=api.proof(raw,states,0,'tbd'))
        tx = split.transform(raw,'xyz','q7')
        j = dict(index=0,axis='xyz',mode='q7',row=0,key='unit',commands=r.sha(tx.tobytes()),
                 slot=0,source='tbd',parent='parent')
        env = dict(CUDA_VISIBLE_DEVICES='',LIBERO_CONFIG_PATH=str(self.root/'pilot/config'))
        for ctx in [patch.dict(os.environ,env),patch.object(r,'registry',return_value=([j],[row])),
                    patch.object(r.old,'recover',return_value=(None,None,raw,states,None)),
                    patch.object(r.old,'measure',side_effect=self.mock)]:
            ctx.start()
            self.addCleanup(ctx.stop)
        self.first = self.root,{},0,False
        self.again = self.root,{},0,True

    @staticmethod
    def mock(trial,reset,tape,folder):
        folder.mkdir()
        states = [r.sha(x.tobytes()) for x in tape]
        return dict(commands_sha256=r.sha(tape.tobytes()),states_sha256=api.pin(states),end=states[-1]),states

    def test_two_phases(self):
        self.assertEqual(r.execute(self.first),'unit')
        with self.assertRaises(FileNotFoundError):
            r.inspect(self.root,{},0)
        other = r.execute(self.again)
        self.assertEqual(r.inspect(self.root,{},0),other)
        with self.assertRaises(FileExistsError):
            r.execute(self.first)
        with self.assertRaises(FileExistsError):
            r.execute(self.again)

    def test_damaged_tape(self):
        r.execute(self.first)
        path = self.root/'unit/sent.npy'
        data = np.load(path,allow_pickle=False)
        data[-1,6] *= -1
        np.save(path,data,allow_pickle=False)
        with self.assertRaises(ValueError):
            r.execute(self.again)
        self.assertFalse((self.root/'unit/verified.json').exists())
        with self.assertRaises(ValueError):
            r.execute(self.again)

    def test_no_reissue_on_unknown(self):
        with patch.object(r.old,'measure',side_effect=RuntimeError('unknown')):
            with self.assertRaises(RuntimeError):
                r.execute(self.first)
        self.assertTrue((self.root/'unit/error.txt').exists())
        with self.assertRaises(FileExistsError):
            r.execute(self.first)

    def test_state_before_command(self):
        r.execute(self.first)
        r.execute(self.again)
        path = self.root/'unit/states.json'
        bad = r.read(path)
        bad[119] = 'a'*64
        path.write_bytes(r.encode(bad))
        with self.assertRaises(ValueError):
            r.inspect(self.root,{},0)


if __name__=='__main__':
    unittest.main()
