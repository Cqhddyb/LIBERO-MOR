from copy import deepcopy
import unittest
import numpy as np

import stress115 as s


class HandoffStress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.jobs = s.roster()

    def test_no_development_overlap(self):
        self.assertEqual(s.sha(s.encode(self.jobs)), '0db7645752456a9242403269109f2e5c0ec9e064f469d54342a4410c73fd0971')
        self.assertFalse({r['key'] for r in self.rows} & {r['key'] for r in s.base.parents()})
        for i in range(0,32,4):
            self.assertEqual({j['reason'] for j in self.jobs[i:i+4]}, set(s.REASONS))
            self.assertEqual({j['mask'] for j in self.jobs[i:i+4]}, set(s.CAMERAS))

    def test_atomic_failover(self):
        obs = dict(robot0_eef_pos=np.zeros(3),robot0_eef_quat=[0,0,0,1],robot0_gripper_qpos=[0,0])
        tape = np.linspace(-1,1,280*7,dtype=np.float32).reshape(280,7)
        for job in self.jobs[:4]:
            seen, views = [], []
            host = s.Hybrid('control',obs,lambda u: seen.append(u) or obs)
            report = s.drive(host,tape,job['reason'],views.append,lambda: [1,2,job['lane']])
            self.assertEqual(report.pop('sync'), [1,2,job['lane']])
            self.assertEqual(report,s.expected_control(job))
            self.assertEqual(views,[140,240])
            self.assertEqual(np.stack(seen).tobytes(),tape.tobytes())

    def test_no_serial_or_fake_worker(self):
        rows = [dict(job=job, sync=[10+i,20+i,i]) for i,job in enumerate(self.jobs[:4])]
        self.assertEqual(s.wave_check(rows), 7)
        for patch in (dict(sync=[30,31,0]), dict(sync=[5,21,1]), dict(job=self.jobs[4])):
            bad = deepcopy(rows)
            bad[0].update(patch)
            with self.assertRaises(ValueError):
                s.wave_check(bad)

    def test_alternate_mask_only_changes_published_evidence(self):
        for j,r in zip(self.jobs,self.rows,strict=True):
            raw, public = s.expected_images(j,r)
            other = dict(j,mask=next(k for k in s.CAMERAS if k != j['mask']))
            a,b = s.expected_images(other,r)
            self.assertEqual(raw,a)
            self.assertNotEqual(public,b)
