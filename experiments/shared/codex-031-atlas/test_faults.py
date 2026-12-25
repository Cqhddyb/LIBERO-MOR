import copy
import json
import unittest
from types import SimpleNamespace as S

import numpy as np
from bank_audit import HERE
from vla_diag_atlas_faults import CAM, POS, WRIST, FINGERS, QUAT, CHANNEL, SensorFault, PhysicsFault


class Channels(unittest.TestCase):
    @staticmethod
    def frame(t):
        return {CAM:np.full((8,12,3),t,np.uint8),WRIST:np.full((8,12,3),t+1,np.uint8),
                POS:np.array([0.,t,t]),FINGERS:np.array([float(t),-t]),QUAT:np.array([1.,0.,0.,0.]),
                'sim_state':'private'}

    def test_dose_and_release(self):
        for mode,channel in CHANNEL.items():
            for strength in (0,1):
                fault=SensorFault(mode,[CAM,WRIST,POS,FINGERS,QUAT],strength=strength)
                for t in range(1,19):
                    obs=self.frame(t);out=fault.advance(t,obs)
                    self.assertNotIn('sim_state',out)
                    for key,v in out.items():
                        self.assertFalse(np.shares_memory(v,obs[key]))
                        np.testing.assert_equal(obs[key],self.frame(t)[key])
                        expected=obs[key].copy()
                        if 11<=t<=16 and strength and key==channel:
                            if key==CAM: expected[2:6,3:9]=127
                            elif key==POS: expected[1]=10
                            else: expected=self.frame(10)[key]
                        self.assertEqual(v.tobytes(),expected.tobytes())
                self.assertEqual(fault.modified,list(range(11,17)) if strength else [])

    def test_nc_and_stasis(self):
        no=SensorFault('wrist_stale',[CAM]);self.assertFalse(no.applicable)
        with self.assertRaisesRegex(ValueError,'NC'): no.advance(1,self.frame(1))
        a=SensorFault('wrist_stale',[WRIST])
        for t in range(1,18): a.advance(t,self.frame(0))
        self.assertEqual(a.modified,[])
        with self.assertRaises(ValueError): a.advance(19,self.frame(1))
        with self.assertRaises(ValueError): SensorFault('wrist_stale',['sim_state'])


class Physics(unittest.TestCase):
    def fake(self):
        class TestEnv:
            def _pre_action(self,cmd,policy_step=False): self.sim.data._data.ctrl[:]=cmd
        n=TestEnv(); n.control_timestep=.05;n.model_timestep=.025
        n.obj_body_id={'box':0}; n.robots=[S(_ref_joint_actuator_indexes=[0,1],_ref_joint_pos_indexes=[0,1])]
        n.sim=S(model=S(_model=S(body_mass=[.2],actuator_trnid=np.array([[0,0],[1,0]]),jnt_qposadr=[0,1])),
                data=S(_data=S(xpos=np.array([[0.,.1,1.]]),ctrl=np.zeros(3),xfrc_applied=np.ones((1,6)))))
        return n

    def test_real_actuator_mapping_required(self):
        n=self.fake();n.sim.model._model.actuator_trnid[1,0]=0
        with self.assertRaises(ValueError): PhysicsFault(n,'shoulder','box')

    def test_restore_even_on_error(self):
        for mode in ('lateral_push','shoulder','zero'):
            n=self.fake();d=n.sim.data._data;probe=PhysicsFault(n,mode,'box')
            with self.assertRaisesRegex(RuntimeError,'abort'):
                for t in range(1,12):
                    with probe.tick(t):
                        for _ in range(2):
                            n._pre_action([2,10,-2]);active=t==11
                            self.assertEqual(d.ctrl.tolist(),[2,8 if active and mode=='shoulder' else 10,-2])
                            self.assertAlmostEqual(d.xfrc_applied[0,1],-2.6 if active and mode=='lateral_push' else 1)
                            if active: raise RuntimeError('abort')
            self.assertNotIn('_pre_action',vars(n))
            np.testing.assert_equal(d.xfrc_applied,np.ones((1,6)))

    def test_omitted_substep(self):
        n=self.fake();p=PhysicsFault(n,'zero','box')
        with self.assertRaises(ValueError):
            with p.tick(1): n._pre_action([2,10,-2])
        self.assertNotIn('_pre_action',vars(n))


class PhysicalReceipt(unittest.TestCase):
    def test_pinned(self):
        from calibrate_faults import summarize,sha
        raw=(HERE/'fault_calibration.json').read_bytes().replace(b'\r\n',b'\n')
        self.assertEqual(sha(raw),'50d0737ec64b4983b76bb3a6a430298c01c23fc7611afa51e9e83c6aca053046')
        doc=json.loads(raw)
        self.assertEqual(summarize(doc['rows']),doc['summary'])

    def test_intention_not_effect(self):
        from calibrate_faults import summarize
        rows=json.loads((HERE/'fault_calibration.json').read_bytes())['rows']
        changed=copy.deepcopy(rows)
        changed[2]['max_j2_rad']=0.
        changed[3]['max_displacement_mm']=0.
        summary=summarize(changed)
        self.assertEqual((summary['j2_requested'],summary['j2_effective'],summary['push_requested'],
                          summary['push_effective']),(4,3,4,3))
        for i,key in ((1,'trace'),(2,'prefix'),(3,'independent_replay_sha256')):
            bad=copy.deepcopy(rows);bad[i][key]='wrong'
            with self.assertRaises(ValueError): summarize(bad)
