"""Synthetic switches and known control trajectories only, never model scores."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read394 as a
from read394 import sdk, path, pin, sha


def mock(job,feedback):
    _,data,controls,fixtures = a.sources()
    i,k,slot,fault = (job[s] for s in ('index','selected','slot','fault'))
    r = deepcopy(controls[i,k,a.arm(slot,fault,feedback)])
    r['key'] = r['motion']['key'] = job['key']
    r['replayed'] = pin(r['motion'])
    if fault is not None and feedback:
        r['wire']['first_request_change'] = job['at']
    example = fixtures['checks'][2 if feedback else 3]
    r['turn'] = dict(header=job['header'],value=feedback,packet=pin(job),ns=1,wait_ns=2,length=256,
                     input_tokens=pin(0),output_tokens=pin(example['generated']),generated=len(example['generated']),
                     response=sha(example['text'].encode()))
    return r


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = a.schedule(0)+a.schedule(31)

    def test_matching(self):
        self.assertEqual(len({r['header'] for r in self.jobs}),24)
        for x,y in zip(self.jobs[::2],self.jobs[1::2]):
            self.assertEqual(x['images'][:2],y['images'][:2])
            self.assertNotEqual(x['images'][2],y['images'][2])
            self.assertEqual(a.text(x),a.text(y))
            self.assertTrue(a.text(x).isascii())
            self.assertLess(len(a.text(x)),2048)

    def test_always_on(self):
        out = a.summarize([mock(j,True) for j in self.jobs],self.jobs)
        self.assertEqual((out['shared'],out['physical']),(8,24))
        x,y = (out['modes'][k] for k in a.MODES)
        self.assertEqual(x['outage']['strict'],4)
        self.assertEqual(x['outage']['as_selected'],8)
        self.assertEqual(y['outage']['strict'],8)
        self.assertEqual(y['outage']['rescued'],6)
        self.assertEqual(y['sham']['false_trigger'],8)
        self.assertEqual(y['pairs']['both_correct'],0)
        self.assertEqual(y['pairs']['always_on'],8)

    def test_discriminate(self):
        out = a.summarize([mock(j,j['fault'] is not None) for j in self.jobs],self.jobs)
        self.assertEqual(out['modes']['given']['pairs']['both_correct'],8)
        self.assertEqual(out['modes']['given']['sham']['false_trigger'],0)
        self.assertEqual(out['modes']['given']['outage']['strict'],8)

    def test_playback(self):
        out = a.summarize([mock(j,False) for j in self.jobs],self.jobs)
        g = out['modes']['given']['outage']
        self.assertEqual((g['strict'],g['missed'],g['rescued'],g['rescuable']),(2,8,0,6))

    def test_bad_receipt(self):
        job = next(j for j in self.jobs if j['fault'])
        for key,value in [('value',1),('wait_ns',0),('header',pin(None))]:
            row = mock(job,True)
            row['turn'][key] = value
            self.assertRaises(ValueError,a.recount,row,job)
        row = mock(job,True)
        row['wire']['first_request_change'] = job['fault']+1
        self.assertRaises(ValueError,a.recount,row,job)
        row = mock(job,False)
        row['host']['photos'][-1] = pin(42)
        self.assertRaises(ValueError,a.recount,row,job)


@unittest.skipIf(sys.flags.no_site,'NumPy runtime required')
class Switch(unittest.TestCase):
    def run_case(self,slot,fault,feedback):
        import numpy as np
        import vla_diag_rua_fixture as f
        tape = f.synthetic()
        obs = dict(zip(f.INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2))))
        sent,seen = [],[]
        def step(u):
            sent.append(u)
            return obs
        def render(c):
            return np.full((256,256,3),len(sent)%256 if c=='agentview' else 255,np.uint8)
        def decide(prompt,frames):
            seen.append(len(sent))
            self.assertEqual([b[0] for b in frames],[t%256 for t in sdk.times(slot)])
            return feedback
        u,v,h,answer = sdk.execute('synthetic',obs,tape.tobytes(),iter(-tape),step,render,slot,fault,'far',True,decide)
        at = sdk.times(slot)[2]
        self.assertEqual(seen,[at])
        self.assertEqual(h['captures'],18)
        self.assertEqual(h['reads'],36)
        self.assertEqual(v.tobytes(),np.stack(sent).tobytes())
        expected = tape.copy()
        if answer:
            expected[at:] *= -1
        self.assertEqual(u.tobytes(),expected.tobytes())
        path.transport(u.tobytes(),v.tobytes(),tape.tobytes(),fault)

    def test_boundary(self):
        for slot in range(2):
            for fault in (None,path.RETURNS[slot]):
                for feedback in (False,True):
                    self.run_case(slot,fault,feedback)

    def test_wrong_type(self):
        self.assertRaises(ValueError,self.run_case,1,420,1)
        self.assertRaises(ValueError,self.run_case,1,140,False)


if __name__=='__main__':
    unittest.main()
