import unittest
from types import SimpleNamespace

import numpy as np

import robot_witness as w


def sample(goal):
    cols = ['3'*10 if a in goal.split('-') else '0'*10 for a in w.pc.ATOMS]
    return dict(commands='1'*64, states='2'*64, process='3'*64, events=[[90,110,150],[99,115,173]],
                window=cols, contact=False, strict=True, strict20=None, tolerant=True, other_run3=False)


class Witnesses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = w.schedule()[1]

    def test_unique_dual_jobs(self):
        self.assertEqual(40,len(self.jobs))
        self.assertEqual(len(set(w.identity(*job) for job in self.jobs)),40)
        expected = {j['scene'] for j,g in self.jobs}
        self.assertEqual(len(expected),20)
        for g in ('ap-br','ar-bp'):
            self.assertEqual({j['scene'] for j,b in self.jobs if b==g},expected)

    def test_down_and_short_axis(self):
        for current in ([0,1,0,0], [0,0,1,0]):
            for x in (False,True):
                q = np.asarray(w.wrist(x,current))
                self.assertAlmostEqual(np.linalg.norm(q),1)
                r = 2*np.outer(q[1:],q[1:])-np.eye(3)
                np.testing.assert_allclose(r[:,2],[0,0,-1],atol=1.e-8)
                np.testing.assert_allclose(abs(r[:,1]),[int(x),int(not x),0],atol=1.e-8)

    def test_primitive(self):
        for obj,dims,delta,axis in [('milk',[.052,.053,.131],0,1),('butter',[.076,.04,.017],0,1),
                                   ('macaroni_and_cheese',[.025,.084,.116],0,0),
                                   ('porcelain_mug',[.096,.125,.106],-.04,0)]:
            dest = np.array([.1,-.2])
            p = np.array(w.path(obj,np.array([-.2,0,.8]),np.array(dims),dest,'basket',[0,1,0,0]))
            self.assertEqual(p.shape,(14,8))
            self.assertEqual(p[:,-1].tolist(),[1]*4+[0]*7+[1]*3)
            self.assertAlmostEqual(p[6,2]-p[3,2],.204)
            self.assertAlmostEqual(p[10,2]-p[3,2],.153)
            np.testing.assert_allclose(p[9,:2],dest+[delta,0])
            self.assertAlmostEqual(abs((2*np.outer(p[0,4:7],p[0,4:7])-np.eye(3))[axis,1]),1)

    def test_stage_local_movement(self):
        poses = np.zeros((w.STEPS+1,3))
        poses[3:,0] = .2
        poses[3:,2] = .06
        rec = SimpleNamespace(poses={'obj':poses},fingers=[{'obj':3}]*w.STEPS)
        self.assertEqual(w.event(rec,'obj',0),[3,3,3])
        self.assertEqual(w.event(rec,'obj',1),[3,None,None])
        rec.fingers[1] = {}
        self.assertEqual(w.event(rec,'obj',0),[5,5,5])

    def test_not_just_endpoint(self):
        for g in w.BRANCHES:
            r = sample(g)
            self.assertEqual(w.score(g,r)['witnessed'],1)
            for absent in ([None]*3,[90,None,None],[90,110,None]):
                r['events'][1] = absent
                self.assertEqual(w.score(g,r)['witnessed'],0)
        g = 'ap-br'
        r = sample(g)
        r['window'][0] = '1'*10
        self.assertEqual(w.score(g,r)['witnessed'],0)
        r = sample(g)
        r['window'][1] = '0000000001'
        self.assertEqual(w.score(g,r)['witnessed'],0)
        with self.assertRaises(ValueError): w.score('ar-bp',r)
        r['contact'] = True
        with self.assertRaises(ValueError): w.score(g,r)
        for times in ([2,3,4],[84,83,90],[84,100,281],[None,30,31],[84,True,100]):
            r = sample(g)
            r['events'][0] = times
            with self.assertRaises(ValueError): w.score(g,r)

    def test_report_replay_and_identity(self):
        rows = []
        for j,g in self.jobs:
            r = sample(g)
            rows.append(dict(key=w.identity(j,g),physical=r,replay=w.sha(w.encode(r))))
        summary = w.report(rows,self.jobs)['summary']
        self.assertEqual((summary['graphs_both'],summary['total']['witnessed']),(20,40))
        for bad in (rows[:-1],rows[:-1]+[rows[0]],rows[::-1],rows[:-1]+[{**rows[-1],'replay':'0'*64}]):
            with self.assertRaises(ValueError): w.report(bad,self.jobs)


if __name__ == '__main__': unittest.main()
