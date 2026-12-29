"""Synthetic records only, including segmenter identity and whole-square exclusion."""
from copy import deepcopy
import unittest
import numpy as np

import run281 as runner
from run281 import check as c, plan


def fake(job,counts=(86,86,86,86,0)):
    views = {}
    for camera in c.CAMERAS:
        fields = {f:c.pin([job['slot'],f,camera if f in ('T','depth','color') else None]) for f in c.FIELDS}
        views[camera] = dict(fields=fields,roundtrip_px=1e-8,valid_depth=65536)
    sample = dict(views=views,pixels=list(counts),mask=c.pin(job['slot']))
    return dict(ticket=c.ticket(job),reset=job['reset'],trace=job['trace'],end=job['end'],after=job['end'],
                engine='mesa-llvmpipe',samples=0,first=sample,second=deepcopy(sample))


class TestViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster,cls.lead = runner.registry()
        cls.jobs = cls.roster[0]
        cls.novel = plan.load()[0]['unmeasured']

    def test_registration(self):
        pilot = runner.order('pilot',None)
        self.assertEqual(c.pin(pilot),'d9cf5508f9d86911f0f78cc9e3c7934dd891331f165ac23e62e333579713630e')
        self.assertEqual(pilot['ids']+runner.order('rest',c.pin(1))['ids'],sorted(self.roster))
        for args in [('pilot',c.pin(1)),('rest',None),('rest','0'*64),('extra',None)]:
            with self.assertRaises(ValueError):
                runner.order(*args)

    def test_mujoco_id_then_type(self):
        m = np.full((256,256,2),-1,dtype=np.int32)
        m[:2,:20]=[2,5]
        m[7,:]=[1,5]
        m[8,:]=[0,5]
        m[9,:]=[5,4]
        owner = np.array([-1,4,0,2,2,1],dtype=np.int32)
        self.assertEqual(runner.pixel_counts(m,5,owner),[40,0,0,0,256])
        m[1,1]=[6,5]
        with self.assertRaises(ValueError):
            runner.pixel_counts(m,5,owner)

    def test_coverage_floor(self):
        self.assertEqual(c.group(self.jobs,[fake(j) for j in self.jobs]),[])
        self.assertEqual(c.group(self.jobs,[fake(j,[86,85,0,86,50]) for j in self.jobs]),[1,2])
        rows = [fake(j) for j in self.jobs]
        rows[2] = fake(self.jobs[2],[86,85,0,86,50])
        with self.assertRaisesRegex(ValueError,'changed with instruction'):
            c.group(self.jobs,rows)

    def test_repeat_and_cross_prompt(self):
        for cam in c.CAMERAS:
            for key in ('T','color','depth'):
                rows = [fake(j) for j in self.jobs]
                for sample in ('second','first'):
                    rows[-1][sample]['views'][cam]['fields'][key] = c.pin('drift')
                    with self.assertRaises(ValueError):
                        c.group(self.jobs,rows)

    def test_no_swaps_or_copy(self):
        front,wrist = c.CAMERAS
        for copy in (True,False):
            rows = [fake(j) for j in self.jobs]
            for k in ('first','second'):
                views = rows[0][k]['views']
                views[front],views[wrist] = views[wrist],views[wrist if copy else front]
            with self.assertRaises(ValueError):
                c.group(self.jobs,rows)

    def test_no_drift(self):
        for patch in [dict(trace=c.pin('drift')),dict(after=c.pin(0)),dict(reset='x'),dict(engine='gpu'),
                      dict(samples=False),dict(ticket=c.ticket(self.jobs[1]))]:
            with self.assertRaises(ValueError):
                c.validate(self.jobs[0],dict(fake(self.jobs[0]),**patch))
        for k,v in [('roundtrip_px',1e-5),('valid_depth',65535)]:
            sample = fake(self.jobs[0])['first']
            sample['views'][c.CAMERAS[1]][k]=v
            with self.assertRaises(ValueError):
                c.inspect(sample)

    def test_summary(self):
        rows = [fake(j) for group in self.roster.values() for j in group]
        rows[:4] = [fake(j,[86,85,86,86,0]) for j in self.jobs]
        summary = c.summary(self.roster,rows,self.novel)
        before = summary['before']['all']
        self.assertEqual([before[k] for k in ('starts','requests','semantics','not_in_262','not_in_262_requests')],
                         [151,604,172,38,122])
        self.assertEqual(summary['admitted']['all']['requests'],600)
        self.assertEqual(summary['below_threshold'],{'0':[1]})
        for bad in (rows[:-1],rows[4:]+rows[:4],rows[:4]+rows[:-4]):
            with self.assertRaises(ValueError):
                c.summary(self.roster,bad,self.novel)
