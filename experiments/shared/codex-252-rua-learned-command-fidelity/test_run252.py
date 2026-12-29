"""Synthetic runner faults: never load assets, a simulator, a policy or a private command."""
from pathlib import Path
import os
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run252 as r


def fake_measure(trial,reset,tape,directory):
    directory.mkdir()
    states = [r.sha(row.tobytes()) for row in tape]
    return dict(states_sha256=r.api.pin(states),end=states[-1],commands_sha256=r.sha(tape.tobytes())),states


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.out = self.home/'episodes'
        for name in r.SOURCES:
            (self.home/name).mkdir()
        self.rows = []
        self.raw = {}
        for i,src in enumerate(r.SOURCES):
            tape = np.random.default_rng(100+i).uniform(-1,1,(280,7)).astype('<f4')
            photo, states = fake_measure(None,None,tape,self.home/str(i))
            self.raw[i] = None,None,tape,states,photo
            self.rows.append(dict(slot=i,source=src,parent='parent'+str(i),physical=r.api.pin(photo),
                                  proof=r.api.proof(tape,states,i,src),keys={m:r.api.pin([i,m]) for m in r.MODES}))
        self.measure = self.stub('measure',fake_measure)
        self.stub('recover',lambda roots,row:self.raw[row['slot']])
        self.stub('inventory',lambda:self.rows)
        self.stub('verify_assets',lambda:124)
        self.stub('configure',lambda p:{})
        self.stub('prior',lambda:{'stack':{}})
        env = patch.dict(os.environ,CUDA_VISIBLE_DEVICES='',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
        env.start()
        self.addCleanup(env.stop)

    def stub(self,name,handle):
        ctx = patch.object(r,name,side_effect=handle)
        self.addCleanup(ctx.stop)
        return ctx.start()

    def arguments(self,phase,control=None):
        x = r.order(phase,control,None)
        r.save(self.home/(phase+'.permit'),x)
        return SimpleNamespace(phase=phase,pilot=None,control=control,audit=False,permit=r.api.pin(x),
                               out=self.out,tbd=self.home/'tbd',molmo=self.home/'molmo')

    def control(self):
        r.main(self.arguments('control'))
        return r.read(self.out/'control'/'complete.json')

    def test_order(self):
        control = 'a'*64
        self.assertEqual(r.api.pin(r.order('control',None,None)),
                         '88824177cc9de8f07b7e8c29d0ce388b97511a212353e33b6f34edbc6abab267')
        for a in [('pilot',None,None),('control',control,None),('shard1',control,None),
                  ('pilot',False,None),('pilot','x'*64,None),('pilot','a'*63,None),('shard6',control,control)]:
            with self.assertRaises(ValueError):
                r.order(*a)
        jobs = [tuple(x) for phase in r.PARTS for x in r.tasks(phase)]
        self.assertEqual(len(jobs),378)
        self.assertEqual(set(jobs),{(i,m) for i in range(126) for m in r.CODECS})

    def test_seal_and_recheck(self):
        pin = self.control()
        a = self.arguments('pilot',pin)
        def child(*args,**kwargs):
            self.assertEqual(args[0][-1],'--audit')
            r.main(SimpleNamespace(**dict(vars(a),audit=True)))
        with patch.object(r.subprocess,'run',side_effect=child) as sub:
            r.main(a)
            sub.assert_called_once()
        records = r.inspect(self.out,self.rows,'pilot',{})
        self.assertEqual(r.api.pin(records),r.read(self.out/'pilot'/'complete.json'))
        self.assertEqual(self.measure.call_count,10)
        self.assertTrue(all(k['change']['first_state']==121 for k in records))
        with self.assertRaises(ValueError):
            r.main(a)
        self.assertEqual(self.measure.call_count,10)
        key = self.out/records[0]['ticket']['key']
        (key/'verified.json').unlink()
        with self.assertRaises(FileNotFoundError):
            r.inspect(self.out,self.rows,'pilot',{})

    def test_bad_archive(self):
        pin = self.control()
        key = self.out/r.ticket(self.rows[0],'f32')['key']
        cmd = key/'transmitted.npy'
        original = cmd.read_bytes()
        cmd.write_bytes(original[:-1]+bytes([original[-1]^1]))
        with self.assertRaises(ValueError):
            r.earlier(self.out,self.rows,'pilot',pin,None,{})
        cmd.write_bytes(original)
        (key/'states.json').write_bytes(r.encode(['other']*280)+b'\n')
        with self.assertRaises(ValueError):
            r.inspect(self.out,self.rows,'control',{})

    def test_missing_prerequisite(self):
        pin = self.control()
        with self.assertRaises(ValueError):
            r.earlier(self.out,self.rows,'pilot','a'*64,None,{})
        (self.out/self.rows[1]['keys']['q7']).mkdir()
        with self.assertRaises(ValueError):
            r.earlier(self.out,self.rows,'pilot',pin,None,{})
        self.assertEqual(self.measure.call_count,2)

    def test_wrong_permit_or_root(self):
        a = self.arguments('control')
        with self.assertRaises(ValueError):
            r.main(SimpleNamespace(**dict(vars(a),permit='f'*64)))
        self.out.mkdir()
        with self.assertRaises(ValueError):
            r.main(a)
        self.measure.assert_not_called()

    def test_failed_control_is_not_retried(self):
        a = self.arguments('control')
        self.raw[0][-1]['end'] = 'wrong'
        with self.assertRaises(ValueError):
            r.main(a)
        self.assertFalse((self.out/'control'/'complete.json').exists())
        with self.assertRaises(ValueError):
            r.main(a)
        self.assertEqual(self.measure.call_count,1)


if __name__=='__main__':
    unittest.main()
