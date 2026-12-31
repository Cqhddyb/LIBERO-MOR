"""Synthetic fail-closed tests. No worker inference, trial issue, foreign images or actions."""
import copy
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read374 as a
import run374 as host


def fake(mode):
    job = a.task.generate(0,0)[0]
    def head(q):
        return dict(logits=[1.+(k==q) for k in range(4)],packet='1'*64,head=q,branch=0,margin=1.,
                    commands=a.motor_digest(0,q),compute_ns=10)
    upper = dict(head(0),length=10,tokens='a'*64,prompt=a.sha(a.policy.prev.CUE.format(job['instruction']).encode()))
    lower = head(2)
    z = [800000]*280
    t,_ = a.grant(mode,1.,z)
    digest,_ = a.splice(upper,lower,t)
    x = -208465
    chain = ['a'*64]*280
    key = a.key(0,0,mode)
    motion = dict(key=key,start=a.pin(a.initial(0,0)['start']),commands=digest,states=a.pin(chain),raw='c'*64,
                  signals=[[0]*12+[0,0,7,0] for _ in range(280)],sim_us=14000000)
    return dict(key=key,motion=motion,front=a.initial(0,0)['rgb']['agentview'],x=x,brain=upper,skill=lower,
                owner='S'*t+'B'*(280-t),reads=1,clock=[80,20,20,20,20],replay_ns=90,chain=chain,z=z,
                replay=a.pin([x,z,motion]))


class Tests(unittest.TestCase):
    def test_order(self):
        self.assertEqual(a.lock(),a.pin(a.plan()))
        order = Counter(a.sites(i,j) for i in range(16) for j in range(2))
        self.assertEqual(sorted(order.values()),[5,5,5,5,6,6])
        groups = a.plan()['phases']
        self.assertEqual([len(groups[m]) for m in a.PHASES],[12,42,42])
        self.assertEqual(len(set(sum(groups.values(),[]))),96)

    def test_grant(self):
        z = [800000]*280
        self.assertEqual(a.grant('skill',1.,z),(280,None))
        self.assertEqual(a.grant('direct',0.,z),(0,None))
        self.assertEqual(a.grant('hybrid',2.,z),(0,None))
        self.assertEqual(a.grant('hybrid',1.,z),(255,'cap'))
        z[222]=900001
        z[223]=900000
        self.assertEqual(a.grant('hybrid',1.,z),(223,'rise'))
        self.assertRaises(ValueError,a.grant,'hybrid',1.,z[:-1])

    def test_splices(self):
        pairs = a.sealed()
        self.assertEqual(len(pairs),96)
        for k,v in pairs.items():
            b,d,s = map(int,k.split(':'))
            upper = dict(head=d,branch=b,commands=a.motor_digest(b,d))
            lower = dict(head=s,branch=b,commands=a.motor_digest(b,s))
            self.assertEqual(len(v['hashes']),33)
            for t in (223,255):
                self.assertEqual(a.splice(upper,lower,t),(v['hashes'][t-223],v['delta']))
            self.assertRaises(ValueError,a.splice,upper,lower,222)

    def test_missing_cost(self):
        r = dict(compute_ns=7)
        for values in ([21,1,7,7,5],[19,1,6,7,5],[20,1,7,7,0],[True]*5,[a.LIMIT,1,7,7,a.LIMIT-15]):
            self.assertRaises(ValueError,a.timing,values,r,r)

    def test_triads(self):
        rows = [fake(m) for m in a.sites(0,0)]
        self.assertEqual([v['writer_ticks'] for v in a.triad(rows,0,0)],[0,280,255])
        self.assertRaises(ValueError,a.triad,rows[:2],0,0)
        self.assertRaises(ValueError,a.triad,rows[::-1],0,0)
        for key,bad in [('x',-298465),('owner','S'*280),('front','f'*64),('reads',2),('replay','0'*64)]:
            self.assertRaises(ValueError,a.triad,[dict(rows[0],**{key:bad})]+rows[1:],0,0)
        bad = copy.deepcopy(rows)
        bad[2]['brain']['logits'][-1]=0.25
        self.assertRaises(ValueError,a.triad,bad,0,0)
        bad = copy.deepcopy(rows)
        bad[2]['motion']['signals'][0][1] = 3
        bad[2]['replay'] = a.pin([bad[2]['x'],bad[2]['z'],bad[2]['motion']])
        self.assertRaises(ValueError,a.triad,bad,0,0)


if __name__=='__main__':
    unittest.main()
