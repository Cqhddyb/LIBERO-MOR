from unittest.mock import patch
import unittest
import numpy as np

from bank_audit import bank
import vla_diag_atlas_metrics as p


class Process(unittest.TestCase):
    def setUp(self):
        self.scene=bank.SCENES['main--butter--red_coffee_mug']
        self.goal='ap'
        self.poses={k+'_1':np.tile([0.,0.,.9,0.,0.,1.],(41,1)) for k in self.scene.objects}
        self.fingers=[{} for _ in range(40)]
        self.fingers[0:3]=[{'butter_1':3}]*3
        self.goal_met=[False]*10+[True]*30
        self.cmd=[1]*3+[-1]*37
        self.mug='white_yellow_mug_1'

    def score(self,**extra):
        kw=dict(goal_met=self.goal_met,horizon=40,fingers=self.fingers,executed_gripper=self.cmd,
                poses=self.poses,robot_touch=[list(f) for f in self.fingers])
        return p.score(self.scene.id,self.goal,**{**kw,**extra})

    def test_clean_and_retry(self):
        s=self.score()
        self.assertTrue(s['quality']['first_pass'])
        self.assertTrue(s['terminal']['strict20'])
        self.cmd[6:9]=[1]*3
        self.fingers[6:9]=self.fingers[:3]
        t=self.score()
        self.assertTrue(t['terminal']['strict'])
        self.assertTrue(t['quality']['with_regrasp'] and t['quality']['with_extra_close'])
        self.assertTrue(t['quality']['non_first_pass'])
        self.assertEqual(t['close_segments'],[3,9])
        self.assertEqual(p._episodes([1]*3+[-1,-1]+[1]*4),[3])

    def test_dual_transfer(self):
        self.goal='ap-br'
        self.cmd[6:9]=[1]*3
        self.fingers[6:9]=[{'red_coffee_mug_1':3}]*3
        self.assertTrue(self.score()['quality']['first_pass'])
        self.assertFalse(self.score()['extra_close'])

    def test_incidental_versus_returned(self):
        self.fingers[-1]={self.mug:1}
        self.poses[self.mug][13,0]=.01
        self.poses[self.mug][7,3:]=[np.sin(np.pi/18),0,np.cos(np.pi/18)]
        s=self.score()
        self.assertFalse(s['terminal']['strict'])
        self.assertTrue(s['quality']['with_light_contact'])
        self.assertFalse(s['quality']['first_pass'])
        self.poses[self.mug][13,0]=.01001
        self.assertFalse(self.score()['quality']['tolerant'])
        self.poses[self.mug][13,0]=0
        self.poses[self.mug][7,3:]=[1,0,0]
        self.assertFalse(self.score()['quality']['tolerant'])
        self.fingers[-1]={}
        self.assertTrue(self.score()['terminal']['strict'])
        self.assertFalse(self.score()['quality']['tolerant'])

    def test_gripper_release_and_impact(self):
        self.fingers[-1]={'butter_1':1}
        self.assertFalse(self.score()['quality']['tolerant'])
        self.fingers[-1]={'plate_1':3}
        self.assertTrue(self.score()['quality']['tolerant'])
        t=[list(x) for x in self.fingers]
        t[4:7]=[[self.mug]]*3
        self.assertFalse(self.score(robot_touch=t)['quality']['tolerant'])

    def test_missing_or_incomplete(self):
        self.assertIsNone(self.score(poses=None)['quality'])
        self.assertIsNone(self.score(robot_touch=None)['quality'])
        self.assertIsNone(self.score()['clock'])
        for bad in (dict(horizon=39),dict(robot_touch=[[]]*40),dict(poses={}),dict(executed_gripper=[2]*40)):
            with self.assertRaises(ValueError): self.score(**bad)
        self.poses[self.mug][27,3:]=0
        with self.assertRaises(ValueError): self.score()

    def test_late_loss(self):
        self.goal_met[-1]=False
        s=self.score()
        self.assertEqual(s['terminal']['strict_first'],20)
        self.assertTrue(s['terminal']['endpoint_strict_loss'])
        self.assertFalse(s['quality']['tolerant'])
        self.goal_met[10]=False
        self.assertIsNone(self.score()['terminal']['strict20'])


class Clock(unittest.TestCase):
    def setUp(self):
        self.record=dict(wall_ns=[i*10**7 for i in range(11)],sim_s=[1+i*.05 for i in range(11)],
                         requests_ns=[(0,40000000),(20000000,80000000)],
                         blocked_ns=[(10000000,30000000),(22000000,50000000)])

    def test_overlap_and_cutoff(self):
        r=p.clock_report(self.record,10,5)
        s=r['full']
        self.assertAlmostEqual(s['wall_minus_sim_s'],-.4)
        self.assertEqual(s['blocked_s'],.04)
        self.assertEqual(s['request_sum_s'],.1)
        self.assertEqual(s['request_union_s'],.08)
        self.assertEqual(s['p50_ms'],50.)
        self.assertEqual(s['nonblocking_inflight_s'],.04)
        self.assertEqual(r['first_strict']['p95_ms'],40.)
        self.assertEqual(r['first_strict']['inflight_calls'],1)
        self.assertEqual(r['first_strict']['request_sum_s'],.07)

    def test_clock_errors(self):
        for bad in (dict(sim_s=[1.]*11),dict(wall_ns=[0]*11),dict(blocked_ns=[(1,90000000)]),
                    dict(requests_ns=[]),dict(requests_ns=[(2,1)]),dict(requests_ns=None)):
            with self.assertRaises(ValueError): p.clock_report({**self.record,**bad},10,None)
        s=p.clock_report(dict(self.record,requests_ns=[],blocked_ns=[]),10,None)
        self.assertIsNone(s['first_strict'])
        self.assertIsNone(s['full']['p95_ms'])

    def test_observer(self):
        c=p.EpisodeClock()
        with patch.object(p.time,'perf_counter_ns',side_effect=[0,1,7,9]):
            c.mark(0.)
            self.assertEqual(c.synchronous(sum,[1,2]),3)
            c.mark(.05)
        self.assertEqual(p.clock_report(c.fields(),1,None)['full']['blocked_s'],6e-9)
