"""Synthetic unit and path checks: does not instantiate an environment."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from proof489 import *


def fixture():
    return dict(atoms=[[], [], [[10,520]], [[21,520]]],contact={WHITE:[[[1,5]],[[1,4]]]},
                raised={WHITE:[[3,12]],YELLOW:[]},upright={k:[[1,N]] for k in CUPS})


class TestProof(unittest.TestCase):
    def test_intervals(self):
        for iv in ([], [[1,N]], [[1,2],[5,7],[N,N]]):
            self.assertEqual(runs(bits(iv)),iv)
        for iv in ([[0,3]],[[2,6],[7,N]],[[9,1]],[[4,N+1]],[[True,3]]):
            self.assertRaises(ValueError,bits,iv)

    def test_follow(self):
        v = fixture()
        r = assess(PLATES,v)
        self.assertEqual(r['score']['strict_first'],30)
        self.assertTrue(r['score']['strict20'])
        self.assertFalse(r['detail']['loaded_then_subgoal_upright'])
        v['contact'][RIGHT] = [[],[[50,50],[520,520]]]
        s = assess(PLATES,v)['score']
        self.assertFalse(s['strict20'] or s['strict'])
        self.assertTrue(s['relaxed'])

    def test_switch(self):
        v = fixture()
        v['contact'] = {WHITE:[[[1,2]],[[1,2]]],YELLOW:[[[3,3]],[[3,3]]]}
        r = assess(PLATES,v)
        self.assertEqual(r['score']['grasp_first'],3)
        self.assertIsNone(r['detail']['cups'][WHITE]['loaded35'])
        self.assertIsNone(r['detail']['cups'][YELLOW]['bilateral3'])

    def test_door(self):
        v = fixture()
        self.assertRaises(ValueError,assess,OVEN,v)
        v['atoms'][1] = v['atoms'][3] = [[492,N]]
        r = assess(OVEN,v)
        self.assertTrue(r['score']['strict'] and r['detail']['inside_before_close'])
        self.assertIsNone(r['score']['strict20'])
        v['contact'][YELLOW] = [[[2,4]],[]]
        self.assertTrue(assess(OVEN,v)['score']['other_run3'])

    def test_upright(self):
        v = fixture()
        v['atoms'][1] = v['atoms'][3]
        self.assertTrue(assess(OVEN,v)['detail']['loaded_then_subgoal_upright'])
        v['upright'][WHITE] = [[1,518]]
        r = assess(OVEN,v)
        self.assertFalse(r['detail']['loaded_then_subgoal_upright'])
        self.assertTrue(r['score']['strict'])

    def test_scope(self):
        self.assertEqual(schedule('plates1-test'),('plates1',PLATES,[1,2,3,4]))
        self.assertEqual(schedule('oven1-dev'),('oven1',OVEN,[0]))
        for label in ('other1-dev','oven1','../oven1-dev','plates0-dev'):
            self.assertRaises(ValueError,schedule,label)

    @unittest.skipIf(sys.flags.no_site,'numeric path check')
    def test_bounded(self):
        from motion489 import action, np
        from robot489 import valid
        actual = np.zeros(3),np.eye(3)
        cmd = action(actual,(np.ones(3),np.eye(3)),1)
        trace = np.tile(cmd,(N,1))
        valid(trace)
        self.assertRaises(ValueError,valid,trace[1:])
        trace[0,1] = 1.001
        self.assertRaises(ValueError,valid,trace)
        trace[0,1] = np.nan
        self.assertRaises(ValueError,valid,trace)

    @unittest.skipIf(sys.flags.no_site,'numeric path check')
    def test_synthetic_programs(self):
        import oven1, oven2, oven3, oven4, oven5, plates1
        from motion489 import Arm,np
        from types import SimpleNamespace as NS
        from robot489 import valid
        class Fake(Arm):
            def __init__(self):
                self.start = self.aim = np.zeros(3)
                self.rot = np.diag([1.,-1.,-1.])
                self.local = np.eye(3)
                self.m = NS(site=lambda s:NS(id=0),joint=lambda s:NS(id=0),jnt_qposadr=[0])
                self.d = NS(contact=[],site_xpos=[np.zeros(3)],site_xmat=[np.eye(3)],qpos=[-1.5])
                self.n = 0
            def pos(self,name): return np.zeros(3)
            def tcp(self): return self.aim, self.rot
            def rim(self,*args): return np.array([0.,-.06,.08]),self.rot
        for module in (oven1,oven2,oven3,oven4,oven5,plates1):
            valid(np.stack(list(module.program(Fake()))))


if __name__=='__main__':
    unittest.main()
