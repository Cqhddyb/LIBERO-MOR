"""Synthetic supervision only. No real actions or simulator access."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit420 as a
import motor420 as model


class Fit(unittest.TestCase):
    def test_holdout(self):
        s = dict(id='x',seed=1,requests=['x'],bddl=['x'],items=['x'],meanings=[['m','a']],
                 screen=dict(start=dict(reset='x'),rgb=dict(a='x')))
        t = dict(id='y',seed=2,requests=['y'],bddl=['y'],items=['y'],meanings=[['m','b']],
                 screen=dict(start=dict(reset='y'),rgb=dict(a='y')))
        a.disjoint([s],[t])
        for field in s:
            u = deepcopy(t)
            u[field] = s[field]
            with self.assertRaises(ValueError):
                a.disjoint([s],[u])
        for i in (*a.TEST,52,56,64,-1):
            with self.assertRaises(ValueError):
                a.folder_for(Path('.'),i)

    def test_support_and_rotation(self):
        design = a.read(a.HERE/'design.json')
        self.assertEqual([x['index'] for x in design['development']],list(a.TRAIN))
        self.assertEqual(len(a.permission(design)['views']),24)
        for i,name in enumerate(a.ROOMS[:3]):
            pilot,rest = [set(design['tests'][name][k]) for k in ('pilot','rest')]
            self.assertTrue(pilot.isdisjoint(rest))
            self.assertEqual(len(rest),14)
            self.assertEqual(pilot,{f'400-{j*16+4:02d}' for j in (i,(i-1)%3)})

    def test_average_not_cast_twice(self):
        x = np.zeros((2,2,2,4,280,7),'<f4')
        x[0] = .75
        x[1] = -.5
        v = a.banks(x)
        self.assertEqual(v['pooled'].shape,(1,2,2,280,7))
        self.assertTrue((v['pooled']==.125).all())
        self.assertTrue((v['routed']==x[:,:,:,0]).all())
        x[0,0,1,1,4,3] = np.nan
        with self.assertRaises(ValueError):
            a.banks(x)

    def test_group_and_direction_are_visual(self):
        image = np.zeros((256,256,3),np.uint8)
        centers = np.zeros((2,64,64,3),'<i4')
        visual = np.zeros((2,4,2,64,64,3),'<i4')
        self.assertEqual(model.decide(image,0,centers,visual),(0,0))
        centers[1] = 8*16*255
        visual[1,3,1] = 2*16*255
        image.fill(255)
        self.assertEqual(model.decide(image,3,centers,visual),(1,1))
        self.assertEqual(model.decide(image,2,centers,visual),(1,0))

    def test_same_vision_different_motor(self):
        import upper420
        obs = dict(instruction=a.read400.task.generate(0,0)[0]['instruction'],
                   agentview_image=np.ones((256,256,3),np.uint8))
        for n in (1,2):
            for cls in (model.Policy,upper420.Policy):
                p = cls.__new__(cls)
                p.centers = np.zeros((2,64,64,3),'<i4')
                p.centers[1] = 128
                p.visual = np.zeros((2,4,2,64,64,3),'<i4')
                p.motor = np.zeros((n,2,2,280,7),'<f4')
                if n==2:
                    p.motor[1,0,0] = .5
                p.reset()
                for j in range(14):
                    y = p.predict(obs if j==0 else {})
                    if j<10 and cls is upper420.Policy:
                        self.assertIsNone(y)
                    else:
                        self.assertEqual(y.shape,(20,7))
                        self.assertTrue((y==(.5 if n==2 else 0.)).all())


if __name__=='__main__':
    unittest.main()
