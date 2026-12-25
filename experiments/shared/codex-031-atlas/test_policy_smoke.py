import unittest
import numpy as np

from policy_smoke import INTERFACE, jobs, key, lock
from vla_diag_atlas_session import Trial, applicable, faults, observation_change, paired_effect,terminal_readout


class PolicyTests(unittest.TestCase):
    def test_disjoint(self):
        self.assertEqual(lock()['summary']['matched'],5)
        trials=jobs()
        self.assertEqual(len(set(key(t) for t in trials)),15)
        self.assertEqual(sum(bool(t.language and t.language.ambiguous) for t in trials),2)
        self.assertEqual(len(set(key(t) for i in range(5) for t in jobs(i))),75)
        self.assertNotEqual(trials[-1].prompt,trials[-2].prompt)
        with self.assertRaises(ValueError):key(Trial(trials[0].scene_id,1,'br','paraphrase--ap'))

    def test_ambiguity_and_physical_contact(self):
        r=terminal_readout([[1,0,3,2]]*10,jobs()[-1].language)
        self.assertTrue(r['predicates']['ap'])
        self.assertFalse(r['supported']['ap'])
        self.assertTrue(r['supported']['bp'])
        self.assertIsNone(r['language']['determinate_goal_met'])
        self.assertEqual(r['language']['status'],'one_option')
        with self.assertRaises(ValueError):terminal_readout([[1,0,3,2]]*9,None)

    def test_unavailable_and_float32(self):
        spec=dict(rgb_views=[faults.CAM],uses_proprio=False,uses_language=False)
        self.assertTrue(applicable(jobs()[7],spec))
        for t in jobs()[8:]:self.assertFalse(applicable(t,spec))
        a,b=({faults.POS:np.array([0,x,0])} for x in (1.,1.+1e-12))
        self.assertFalse(observation_change(faults.POS,a,b))

    def test_paired_commands(self):
        base=dict(states=list(range(30)),j2_rad=[0]*20,xyz=[[0.,0.,0.]]*20)
        pert=dict(base,j2_rad=[0]*10+[.003]*10,xyz=[[0.,0.,0.]]*10+[[.02,0.,0.]]*10)
        a=np.zeros((30,7));b=a.copy();b[20,3]=1
        self.assertTrue(paired_effect('shoulder',base,pert,a,b)['effective'])
        self.assertEqual(paired_effect('lateral_push',base,pert,a,b)['max_displacement_mm'],20.)
        self.assertEqual(paired_effect('wrist_stale',base,pert,a,b)['first_action_change'],21)
        with self.assertRaises(ValueError):paired_effect('zero',base,pert,a,b)
        b[19,3]=1
        with self.assertRaises(ValueError):paired_effect('shoulder',base,pert,a,b)
