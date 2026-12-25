import unittest
import numpy as np

from sightlines import SIDE, bank, directions, flags, motion, roster, summary


class SettlingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.jobs = roster()
        cls.rows = [dict(start_id=bank.SCENES[s].start(i)['start_id'], trace=t, end=e,
                         drift_mm=[25.]*5, slot_mm=[35.]*5, tilt_deg=[20.]*5,
                         hits=[12,12,12,12,0], not_nearest=[]) for s,i,t,e,_ in cls.jobs]

    def test_camera(self):
        r = directions(90, np.eye(3))
        self.assertEqual(r.shape, (SIDE**2,3))
        np.testing.assert_allclose(np.linalg.norm(r,axis=1), 1)
        np.testing.assert_allclose(r[0,:2]/(-r[0,2]), [-95/96,95/96])
        np.testing.assert_allclose(r[0,:2], -r[-1,:2])
        self.assertTrue((r[:,2] < 0).all())

    def test_transient_and_return(self):
        xy = np.zeros((31,5,2)); xy[:,:,0] = np.arange(5)*200
        axis = np.zeros((31,5,3)); axis[:,:,2] = 1
        xy[2,1,1] = 40
        axis[5,2,2] = -1
        xy[-1,3,0] -= 200
        v = motion(xy,axis,xy[0])
        self.assertEqual(v['not_nearest'],[3])
        self.assertEqual(v['drift_mm'][1],40)
        self.assertEqual(v['tilt_deg'][2],180.)
        with self.assertRaises(ValueError): motion(xy[:-1],axis,xy[0])

    def test_old_failures_stay(self):
        a = summary(self.rows,self.jobs)
        self.assertEqual(a['total'], dict(prior=887,measured=900,layout=900,sightline=900,joint=887))
        self.assertEqual((a['graphs'],a['semantic_goals'],a['scene_tasks']), (180,210,1080))
        r = self.rows[0]
        self.assertEqual(flags(dict(r,hits=[11,12,12,500,0]),self.jobs[0]), ['sightline'])
        self.assertEqual(flags(dict(start_id=r['start_id'],exception='InvalidReset'),self.jobs[0]), ['exception'])

    def test_reject_corruption(self):
        r = self.rows[0]
        for change in [dict(hits=[12]*4+[9216]),dict(end=''),dict(slot_mm=[float('nan')]*5),
                       dict(raw_image=[]),dict(not_nearest=[5]),dict(trace=self.rows[1]['trace'])]:
            with self.assertRaises(ValueError): flags(dict(r,**change),self.jobs[0])
        with self.assertRaises(ValueError): summary(self.rows[1:],self.jobs)
        with self.assertRaises(ValueError): summary(self.rows[::-1],self.jobs)
