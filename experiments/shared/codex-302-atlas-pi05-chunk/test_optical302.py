"""Offline controls. No model or renderer; fixture packet commitments are not observations."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import optical302 as o
import vla_diag_atlas_entry as entry


class FirstPacket(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = entry.inventory('pilot')
        cls.samples = []
        for key,r in cls.roster.items():
            h = o.header(r['task']['instruction'])
            e = r['expected']
            p = dict(header=o.digest(h),length=len(h)+393216,rgb=e['rgb'],packet=o.digest(h+b'fixture:'+o.encode(e['rgb'])))
            cls.samples.append(dict(request=key,stable=True,predicates=r['task']['predicates'],actual=deepcopy(e),
                                    before=deepcopy(p),first=deepcopy(p),after_state=e['end']))

    def test_scope(self):
        summary = o.report(self.roster,self.samples)
        self.assertEqual(summary['plan'],'500474e7a24c9b9203860cec376aa42f0230f339a7a7f04ff7f83b1eb8b2c3f0')
        self.assertEqual(summary['policy_calls'],0)
        self.assertIsNone(summary['score'])

    def test_missing_or_repeated(self):
        for samples in (self.samples[:4],self.samples[::-1],self.samples[:11]+self.samples[:1]):
            with self.assertRaises(ValueError):
                o.report(self.roster,samples)

    def test_crossed(self):
        for name in ('before','first'):
            rows = deepcopy(self.samples)
            rows[0][name] = rows[1][name]
            with self.assertRaises(ValueError):
                o.report(self.roster,rows)

    def test_unstable_or_old(self):
        for f in (lambda r:r.update(stable=False), lambda r:r.update(after_state='0'*64),
                  lambda r:r['actual'].update(seed=True),lambda r:r['first'].update(length=0),
                  lambda r:r['actual']['rgb'].update(agentview='0'*64),
                  lambda r:r['before']['rgb'].update(robot0_eye_in_hand='1'*64),
                  lambda r:r['first'].update(proprio=[1]), lambda r:r.update(predicates=[])):
            rows = deepcopy(self.samples)
            f(rows[4])
            with self.assertRaises(ValueError):
                o.report(self.roster,rows)

    def test_byte_direction_and_privacy(self):
        a = np.arange(256*256*3,dtype=np.uint8).reshape((256,256,3))
        b = (a+7).astype(np.uint8)
        def pack(x,y,**extra):
            return o.make_packet(dict(zip(o.FIELDS,[x,y]),**extra),'a prompt')
        base = pack(a,b)
        self.assertEqual(base,pack(a,b,goal='private',robot0_eef_pos=[3,4,5],instruction='forged'))
        self.assertEqual(base['packet'],o.digest(o.header('a prompt')+a.tobytes()+b.tobytes()))
        self.assertNotEqual(base,pack(b,a))
        self.assertNotEqual(base,pack(a[:,::-1],b))
        for bad in [a[1:],a.astype(np.float32),np.zeros_like(a)]:
            with self.assertRaises(ValueError):
                pack(bad,b)


if __name__=='__main__':
    unittest.main()
