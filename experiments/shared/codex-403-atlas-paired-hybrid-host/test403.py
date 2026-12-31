"""No simulator or weights. Exercise both clocks, real policy pipes and rejection paths."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_pair_host as h
import vla_diag_pair_runtime as rt
from vla_diag_pair_runtime import clock
from vla_diag_rua_open_control import observe

UPPER, SKILL = (HERE/f'probe_{k}.py' for k in ('upper','skill'))
CONFIG = h.digest('403 transport-only two-worker smoke; no model or weights')
H = 20
ARCHIVE = HERE.parents[2]/'artifacts/atlas-instruction-pairs-402.zip'


class Gray:
    screen = {'test':True}

    def capture(self,name):
        return np.full((256,256,3),80 if name=='agentview' else 110,np.uint8)


def raw():
    return dict(robot0_eef_pos=np.ones(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                robot0_gripper_qpos=np.zeros(2),privileged='never-on-wire',reward=2.)


def synthetic(ticks,upper,skill,screen=Gray.screen):
    s = dict(ticks=ticks,wall_limit_ns=20_000_000_000,screen=screen)
    return rt.control(s,raw(),lambda _:raw(),Gray(),'probe',dict(chunk=H),upper,skill)


def delegate(obs,cut):
    return None,1


def continuous(obs,cut):
    return np.tile(np.array([-.0,.25,-.75,1.,.00001,-.01,.39],np.float32),(H,1)),1


class TestHost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ARCHIVE.exists():
            raise unittest.SkipTest('build the 402 kit first')
        cls.cat = h.catalog(ARCHIVE)
        cls.upper,cls.skill = h.source(UPPER),h.source(SKILL)
        cls.plan = h.freeze(cls.cat,['367-00'],cls.upper,cls.skill,CONFIG,H)
        cls.s, = h.pairs.select(cls.cat,cls.plan['ids'])

    def test_filtered_inputs(self):
        obs = raw()
        obs.update(agentview_image=Gray().capture('agentview'),robot0_eye_in_hand_image=Gray().capture('other'))
        packet = rt.wire(observe('probe',obs))
        self.assertNotIn(b'never-on-wire',packet)
        self.assertEqual(len(packet),4+5+393216+36)
        self.assertEqual(np.frombuffer(packet[-36:],'<f4').tolist(),[1.,1.,1.,0.,0.,0.,1.,0.,0.])

    def test_processes(self):
        with rt.peer(UPPER,self.upper,H) as upper, rt.peer(SKILL,self.skill,H) as skill:
            data,wall,trace = synthetic(280,upper,skill)
        a = np.frombuffer(data,'<f4').reshape(14,20,7)
        self.assertEqual(a[:,0,6].tolist(),[-.375,-.625]*7)
        self.assertEqual(len(trace['grants']),7)
        self.assertTrue(all(g['returned'] for g in trace['grants']))
        self.assertFalse(trace['grants'][-1]['physical_can_act'])
        self.assertTrue(trace['grants'][0]['physical_can_act'])
        self.assertEqual(trace['camera']['hits'],14)
        self.assertGreater(wall,trace['camera']['ns'])

    def test_direct_and_long_session(self):
        for n in (280,560):
            a,_,sd = synthetic(n,delegate,continuous)
            b,_,dd = synthetic(n,continuous,None)
            self.assertEqual(a,b)
            self.assertEqual(a,continuous(None,None)[0].tobytes()*(n//H))
            self.assertEqual(dd['grants'],[])
            self.assertEqual(sd['grants'][-1]['end'],n)
            self.assertEqual(sd['camera']['captures'],dd['camera']['captures'])
            self.assertEqual(sd['camera']['requests'],2*dd['camera']['requests'])

    def test_gate_before_first_send(self):
        def forbidden(*args):
            self.fail('sent an unqualified observation')
        with self.assertRaises(ValueError):
            synthetic(280,forbidden,None,{'test':False})

    def test_bad_actions_and_ownership(self):
        for v in [np.full((20,7),x,np.float32) for x in (1.01,np.nan,np.inf)]+[np.zeros((19,7),np.float32),np.zeros((20,7))]:
            with self.assertRaises(ValueError):
                synthetic(280,lambda *_:(v,1),None)
        for partner in (None,delegate):
            with self.assertRaises(ValueError):
                synthetic(280,delegate,partner)

    def test_stale_response(self):
        with rt.peer(UPPER,self.upper,H) as upper:
            with self.assertRaises(ValueError):
                upper(b'',clock()-1)

    def test_once(self):
        with TemporaryDirectory() as folder:
            store = Path(folder)
            rt.reserve(store,'abc')
            with self.assertRaises(FileExistsError):
                rt.reserve(store,'abc')
            (store/'STOP').touch()
            with self.assertRaises(ValueError):
                rt.reserve(store,'def')

    def test_scope_and_pins(self):
        bigger = h.freeze(self.cat,['367-00','400-00'],self.upper,self.skill,CONFIG,H)
        self.assertEqual(self.plan['registration']['jobs'],bigger['registration']['jobs'][:2])
        with self.assertRaises(ValueError):
            h.check_plan(self.cat,bigger,h.digest(self.plan))
        for bad in (0,3,40,True):
            with self.assertRaises(ValueError):
                h.freeze(self.cat,['367-00'],self.upper,None,CONFIG,bad)
        with TemporaryDirectory() as d:
            p = Path(d)/'archive'
            p.write_bytes(b'not a trusted zip')
            with self.assertRaises(ValueError):
                h.catalog(p)

    def test_audit(self):
        actor = self.plan['actor']
        data,wall,trace = synthetic(280,delegate,continuous)
        job = self.plan['registration']['jobs'][0]
        row = h.pairs.record(job,screen=self.s['screen'],signals=[[0]*16]*280,sim_us=14000000,wall_ns=wall,wait_ns=28)
        trace.update(screen=job['screen'],commands=h.sha(data),raw=h.sha(b'test'),states=h.sha(b'states'),replay_ns=100)
        trace.update(replayed=h.digest(h.motion(self.s,row,trace)))
        check = lambda t:h.audit(self.s,actor,row,t)
        self.assertEqual(check(trace)['hits'],28)
        for change in (lambda t:t['camera'].update(captures=29),lambda t:t['grants'][0].update(returned=False),
                       lambda t:t['blocks'][0].update(applied=h.sha(b'wrong')),
                       lambda t:t['blocks'][0].update(selected=h.sha(b'bad'),applied=h.sha(b'bad')),
                       lambda t:t['blocks'][0].update(upper_ns=wall),lambda t:t.update(raw=h.sha(b'changed')),
                       lambda t:t.update(replay_ns=0),lambda t:t['blocks'].pop()):
            changed = deepcopy(trace)
            change(changed)
            with self.assertRaises(ValueError):
                check(changed)


if __name__ == '__main__':
    ARCHIVE = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
