"""No model, environment, real observations or real proposals. Executes the local adapter pipes."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import transport450 as study
from transport450 import host, runtime, digest, sha
import vla_diag_rua_preflight as fixture


class Sink(fixture.Sink):
    def __init__(self):
        super().__init__()
        self.actions = self.samples

    step = fixture.Sink.write


class Transport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.motor = np.random.default_rng(450).uniform(-1,1,(280,7)).astype('<f4')
        cls.motor[:,6] = np.sign(cls.motor[:,6])
        cls.actor = dict(upper='0'*64, skill='1'*64, config='2'*64, direct=10, motor=12)
        cls.cat = dict(starts=[dict(id='test',requests=[str(j) for j in range(4)],bddl=['b']*4,seed=123,screen={})])
        cls.native, cls.meta = study.expected(cls.motor.tobytes(),'C')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'motor.bin').write_bytes(cls.native*4)
            up,motor = root/'upper.py',root/'skill.py'
            up.write_bytes(study.adapter('direct'))
            motor.write_bytes(study.adapter('skill'))
            sink = Sink()
            text = 'grasp only the cream cheese and lift it straight up by six centimeters ...'
            with runtime.rt.peer(up,sha(up.read_bytes()),10) as hi, runtime.rt.peer(motor,sha(motor.read_bytes()),12) as lo:
                wall,cls.trace,cls.tape = runtime.control(sink.state(),sink,sink,text,cls.actor,hi,lo)
            cls.sent = b''.join(sink.actions)
            cls.record = dict(wall_ns=wall,wait_ns=sum(b['upper_ns']+b['skill_ns'] for b in cls.trace['blocks']),sim_us=14000000)

    def test_byte_identity(self):
        self.assertEqual(self.tape,self.native)
        self.assertEqual(self.sent,self.native[:7840])
        runtime.check_tapes(self.actor,self.trace['blocks'],self.tape,self.sent)
        self.assertEqual(digest([host.bound(b) for b in self.trace['blocks']]),self.meta['bound'])
        result = host.rhythm(self.actor,self.trace,self.record)
        self.assertEqual([result[k] for k in ('direct_ticks','skill_ticks','returned','terminal','discarded','captures','hits')],
                         [20,260,22,1,4,48,44])

    def test_byte_corruption(self):
        for proposed,applied in ((self.tape[:-1]+b'\x00',self.sent),(self.tape,self.sent[28:]),
                                 (self.tape,self.sent+b'\0'),(self.tape+b'\0',self.sent)):
            with self.assertRaises(ValueError):
                runtime.check_tapes(self.actor,self.trace['blocks'],proposed,applied)

    def test_mixed_counts(self):
        for k,field,value in ((0,'at',True),(0,'skill_packet','0'*64),(0,'skill_ns',0),(12,'writer','skill'),
                              (14,'selected','e'*64),(-1,'used',12),(-1,'used',7)):
            tr = deepcopy(self.trace)
            tr['blocks'][k][field] = value
            with self.assertRaises(ValueError):
                host.rhythm(self.actor,tr,self.record)
        for key in ('hits','captures','requests','ns'):
            tr = deepcopy(self.trace)
            tr['camera'][key] = 0
            with self.assertRaises(ValueError):
                host.rhythm(self.actor,tr,self.record)
        tr = deepcopy(self.trace)
        tr['grants'][-1]['physical_can_act'] = True
        with self.assertRaises(ValueError):
            host.rhythm(self.actor,tr,self.record)
        with self.assertRaises(ValueError):
            host.rhythm(self.actor,self.trace,dict(self.record,wait_ns=1))

    def test_modes(self):
        axes = self.motor[:,:6].astype(np.float64).reshape(140,2,6).mean(axis=1).astype('f').repeat(2,axis=0)
        for m in study.MODES:
            buf,stats = study.encode(self.motor.tobytes(),m)
            rows = np.frombuffer(buf,'<f4').reshape(-1,7)
            np.testing.assert_array_equal(rows[:280,6],self.motor[:,6])
            np.testing.assert_array_equal(rows[280:,:6],0)
            self.assertTrue((rows[280:,6]==self.motor[-1,6]).all())
            y = axes.astype(np.float64)*127
            if m == 'E':
                y = np.diff(np.rint(y.cumsum(axis=0)),axis=0,prepend=np.zeros((1,6)))
            ref = axes if m == 'C' else (np.rint(y)/127).astype('f')
            np.testing.assert_array_equal(rows[:280,:6],ref)
            self.assertEqual(stats['changed_axes'],int((ref!=axes).sum()))

    def test_width_and_identity(self):
        p = host.freeze(self.cat,None,**self.actor)
        q = host.freeze(self.cat,['test'],**dict(self.actor,direct=11,motor=20))
        self.assertNotEqual(digest(p),digest(q))
        self.assertEqual(p['jobs'],q['jobs'])
        for job in p['jobs']:
            old = host.lift.freeze(self.cat,None,self.actor['upper'],self.actor['skill'],self.actor['config'],10)
            self.assertIn(old['jobs'][job['role']]['key'],host.aliases(self.actor,job))
        for bad in (dict(motor=True),dict(direct=0),dict(motor=None),dict(skill=None),dict(direct=21)):
            with self.assertRaises(ValueError):
                host.freeze(self.cat,None,**dict(self.actor,**bad))

    def test_direct_and_all_skill(self):
        for delegated in (False,True):
            sink = Sink()
            policy = lambda msg,cut: (None if delegated else np.zeros((10,7),'f'),1)
            motor = lambda msg,cut: (np.zeros((12,7),'f'),1)
            a = self.actor if delegated else dict(self.actor,skill=None,motor=None)
            wall,tr,data = runtime.control(sink.state(),sink,sink,'test',a,policy,motor if delegated else None)
            runtime.check_tapes(a,tr['blocks'],data,b''.join(sink.actions))
            r = host.rhythm(a,tr,dict(wall_ns=wall,wait_ns=48 if delegated else 28,sim_us=14000000))
            self.assertEqual(r['returned'],24 if delegated else 0)
            self.assertEqual(r['terminal'],int(delegated))

    def test_invalid_unused_tail(self):
        sink = Sink()
        def motor(msg,cut):
            out = np.zeros((12,7),'f')
            if len(sink.samples)==276:
                out[-1,-1] = np.nan
            return out,1
        with self.assertRaises(ValueError):
            runtime.control(sink.state(),sink,sink,'test',self.actor,lambda a,b:(None,1),motor)
        self.assertEqual(len(sink.samples),276)


if __name__=='__main__':
    unittest.main()
