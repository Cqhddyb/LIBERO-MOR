"""Synthetic answer switches over the fixed references; no network or simulation."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read399 as a
from read399 import pin, sha


def mock(j, feedback):
    _,_,controls,fixtures = a.sources()
    i,k,slot,fault = (j[s] for s in ('index','selected','slot','fault'))
    r = deepcopy(controls[i,k,a.arm(slot,fault,feedback)])
    r['key'] = r['motion']['key'] = j['key']
    r['replayed'] = pin(r['motion'])
    if fault is not None and feedback:
        r['wire']['first_request_change'] = j['at']
    example = fixtures['checks'][2 if feedback else 3]
    packets = {d['turn']['header']:d['turn']['packet'] for d in a.counterpart()[1]}
    r['turn'] = dict(header=j['header'], value=feedback, packet=packets.get(j['header'],pin(j)), ns=1,wait_ns=2,
                     length=256,input_tokens=pin(0),output_tokens=pin(example['generated']),
                     generated=len(example['generated']),response=sha(example['text'].encode()))
    return r


class Matched(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = a.schedule(0)+a.schedule(31)

    def test_identity(self):
        self.assertEqual(len({j['key'] for j in self.jobs}),20)
        self.assertEqual(sum('given' in j['modes'] for j in self.jobs),16)
        self.assertEqual(sum('autonomous' in j['modes'] for j in self.jobs),16)
        self.assertEqual(sum(len(j['modes'])==2 for j in self.jobs),12)
        for x,y in zip(self.jobs[::2],self.jobs[1::2]):
            self.assertEqual(x['images'][:2],y['images'][:2])
            self.assertNotEqual(x['images'][2],y['images'][2])
            self.assertEqual(a.text(x),a.text(y))

    def test_trigger_is_not_a_rescue(self):
        for always in (False,True):
            records = [mock(j,always) for j in self.jobs]
            s = a.summarize(records,self.jobs)
            self.assertEqual((s['shared'],s['physical']),(12,20))
            g = s['modes']['given']
            self.assertEqual(g['pairs']['both_correct'],0)
            self.assertEqual(g['sham']['false_trigger'],8*always)
            self.assertEqual(g['outage']['rescued'],6*always)
            self.assertEqual(s['matched']['given']['outage']['rescued_same']['only_8b'],6*always)
            self.assertEqual(s['matched']['autonomous']['outage']['matching_packets'],2)

    def test_selective(self):
        records = [mock(j,j['fault'] is not None) for j in self.jobs]
        for jobs,data in ((self.jobs,records),(self.jobs[:12],records[:12]),(self.jobs[12:],records[12:])):
            g = a.summarize(data,jobs)
            self.assertEqual(g['modes']['given']['pairs']['both_correct'],g['modes']['given']['outage']['n'])
            self.assertEqual(g['modes']['given']['sham']['false_trigger'],0)
        self.assertEqual(a.summarize(records,self.jobs)['modes']['autonomous']['outage']['strict'],6)

    def test_reject_packet_drift(self):
        records = [mock(j,False) for j in self.jobs]
        s = a.summarize(records,self.jobs)
        records[-1]['turn']['packet'] = pin(None)
        self.assertRaises(ValueError,a.match,s['rows'],records,'given')
        self.assertRaises(ValueError,a.match,s['rows'][:-1],records[:-1],'given')
        self.assertRaises(ValueError,a.match,s['rows'],records[::-1],'autonomous')

    def test_reject_early_or_reused(self):
        job = next(j for j in self.jobs if j['fault'])
        r = mock(job,True)
        r['wire']['first_request_change'] = job['fault']+1
        self.assertRaises(ValueError,a.recount,r,job)
        r = mock(job,False)
        r['key'] = a.counterpart()[0][0]['key']
        self.assertRaises(ValueError,a.recount,r,job)


if __name__=='__main__':
    unittest.main()
