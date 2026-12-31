"""No live policy calls, simulator steps, original pixels or native tapes."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read377 as r
import run377


class Tests(unittest.TestCase):
    def test_bounds(self):
        for states in product(list(product((False,True),(True,False,None))),repeat=3):
            possible = {k:[] for k in ('always','best','gains','losses')}
            d = [a for a,b in states]
            for g in product(*[(False,True) if v is None else (v,) for _,v in states]):
                possible['always'].append(sum(g))
                possible['best'].append(sum(x or y for x,y in zip(d,g)))
                possible['gains'].append(sum(y and not x for x,y in zip(d,g)))
                possible['losses'].append(sum(x and not y for x,y in zip(d,g)))
            self.assertEqual(r.bounds(states),{k:[min(v),max(v)] for k,v in possible.items()})
        self.assertRaises(ValueError,r.bounds,[(True,0)])

    def test_scope(self):
        p, rows, lookup = r.lock()
        self.assertEqual(len(rows),32)
        self.assertEqual(len(lookup),96)
        self.assertEqual(len(set(r.permit(p)['keys'])),13)
        self.assertEqual([sum(c['source']==k for c in p['cells']) for k in ('missing','identical','observed')],[13,8,11])
        for c,row in zip(p['cells'],rows,strict=True):
            if c['source']=='missing':
                self.assertFalse(row['requested'])
                self.assertNotIn(c['expected'],c['offers'])
                self.assertNotEqual(*c['offers'])
            else:
                self.assertIsNone(c['key'])
                self.assertIsNone(c['back'])

    def test_avoid_duplicate_branch(self):
        pool = set()
        claims = [r.pin(t) for t in range(33)]
        r.claim(pool,claims)
        for x in (claims,claims[:-1],claims[1:]+[r.pin('unseen')],[r.pin(t) for t in range(32,65)]):
            self.assertRaises(ValueError,r.claim,pool,x)

    def test_seam(self):
        i,j = 0,0
        req = r.pin('demo')
        z = [0]*280
        z[223] = 100000
        states = [r.pin(t) for t in range(280)]
        signals = [[0]*14+[7,0] for _ in range(280)]
        key = r.pin(req)
        motion = dict(key=key,commands=r.pin('issued'),raw=r.pin('raw'),signals=signals,states=r.pin(states),
                      start=r.pin(r.a.initial(i,j)['start']),sim_us=14000000)
        x = -1
        observed = {(req,'skill'):dict(x=x,z=z,chain=states,motion=motion)}
        data = dict(key=key,x=x,z=z,owner='S'*223+'B'*57,motion=motion,chain=states,wall_ns=5,replay_ns=3,
                    replay=r.pin([x,z,motion]))
        cell = dict(index=i,role=j,request=req,key=key,source='missing',expected=motion['commands'],back=223,trigger='rise')
        self.assertFalse(r.verify_forced(cell,data,observed))
        for name, value in [('expected',key),('back',224),('trigger','cap'),('source','identical')]:
            self.assertRaises(ValueError,r.verify_forced,dict(cell,**{name:value}),data,observed)
        for name,value in [('request',key),('replay',key),('wall_ns',0),('owner','S'*280),('x',0)]:
            self.assertRaises(ValueError,r.verify_forced,cell,dict(data,**{name:value}),observed)
        for t in (0,222):
            altered = states.copy()
            altered[t] = r.pin(333)
            m = dict(motion,states=r.pin(altered))
            changed = dict(data,chain=altered,motion=m,replay=r.pin([x,z,m]))
            self.assertRaises(ValueError,r.verify_forced,cell,changed,observed)
        z2 = z.copy()
        z2[223] += 1
        self.assertRaises(ValueError,r.verify_forced,cell,dict(data,z=z2,replay=r.pin([x,z2,motion])),observed)


if __name__=='__main__':
    unittest.main()
