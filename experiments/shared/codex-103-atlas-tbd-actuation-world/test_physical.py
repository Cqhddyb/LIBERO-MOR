from copy import deepcopy
import unittest
import numpy as np
import physical as p


class TestProtocol(unittest.TestCase):
    def test_pair_ids(self):
        jobs=p.locked()['jobs']
        self.assertEqual(len({j['key'] for j in jobs}),40)
        self.assertEqual(len({j['reference_key'] for j in jobs}),20)
        self.assertFalse({r['key'] for _,r in p.references()} & {j['key'] for j in jobs})
        for a,b in zip(jobs[::2],jobs[1::2],strict=True):
            self.assertEqual(a['reference_key'],b['reference_key'])
            self.assertEqual((a['mode'],b['mode']),p.MODES)

    def test_active_and_zero_gate(self):
        j=dict(mode='shoulder',ticks=280,substeps=25,triggers=list(range(37,43)),J2_modulations=150,
               push_substeps=0,body_mass_kg=.1,force_y_N=0,max_abs_requested_Nm=15,
               max_abs_sent_Nm=12,max_abs_torque_delta_Nm=3)
        p.actuation(j,'shoulder',1)
        for edit in [dict(triggers=[37]),dict(J2_modulations=149),dict(max_abs_sent_Nm=14)]:
            with self.assertRaises(ValueError):
                p.actuation(dict(j,**edit),'shoulder',1)
        with self.assertRaises(ValueError):
            p.actuation(j,'shoulder',0)

    def test_no_effect_and_delayed_feedback(self):
        raw = dict(states=['x']*280,j2_rad=[0.]*48,xyz=np.zeros((48,3)).tolist())
        ref = dict(key='clean',detail=raw,actions=np.zeros((280,7)).tolist())
        probe = deepcopy(ref)
        probe.update(job=dict(mode='shoulder',reference_key='clean'))
        probe['detail']['target_touched_before_trigger']=False
        self.assertEqual(p.effect(ref,probe)['reasons'],['insufficient_effect'])
        probe['detail']['j2_rad'][36]=.001
        probe['detail']['states'][36]='after'
        probe['actions'][48][1]=.7
        self.assertEqual(p.effect(ref,probe)['status'],'eligible')
        self.assertEqual(p.effect(ref,probe)['first_changed_after_window'],49)
        probe['job']['mode']='lateral_push'
        self.assertEqual(p.effect(ref,probe)['status'],'invalid')
        probe['detail']['xyz'][47][0]=.01
        self.assertEqual(p.effect(ref,probe)['status'],'eligible')
        probe['actions'][47][2]=.01
        probe['detail']['states'][35]='before'
        self.assertEqual(len(p.effect(ref,probe)['reasons']),2)
