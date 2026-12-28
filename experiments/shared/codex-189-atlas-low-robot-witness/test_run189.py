from copy import deepcopy
import unittest

import run189 as r


def fixture(i):
    goal = r.job(i)['goal']
    x = dict(commands='0'*64,states='1'*64,process='2'*64,events=[[3,4,5],[12,30,140]],
             window=['3'*10 if g in goal.split('-') else '0'*10 for g in r.w.pc.ATOMS],contact=False,
             strict=True,strict20=None,tolerant=True,other_run3=False)
    return dict(ticket=r.ticket(i),physical=x,replay=r.sha(r.encode(x)))


class Witness(unittest.TestCase):
    def test_inputs(self):
        jobs,pin = r.locked()
        self.assertEqual(pin,'287074dadad21ed7e8abae6d4c1748bf31dc7c2c0fad24512acb8efd1d4d5512')
        self.assertEqual(len(set(j['key'] for j in jobs)),180)
        self.assertEqual(len({j['scene'] for j in jobs[:8]}),4)
        self.assertEqual(len({j['semantic'] for j in jobs}),132)
        for a,b in zip(jobs[::2],jobs[1::2],strict=True):
            self.assertEqual((a['goal'],b['goal']),r.w.BRANCHES)
            self.assertTrue(all(a[k]==b[k] for k in ('trace','end','slot','seed','scene','start')))
            self.assertNotEqual(a['bddl'],b['bddl'])
            scene = r.g.scene(a['slot'])
            sig = r.signature(scene)
            self.assertNotEqual(sig.id,scene.id)
            self.assertNotEqual(sig.compile(0,a['goal'])[0]['bddl_sha256'],a['bddl'])
            self.assertEqual(scene.objects,sig.objects)
        for i in (-1,180,True):
            with self.assertRaises(ValueError):
                r.job(i)

    def test_not_predicate_only(self):
        row = fixture(0)
        self.assertEqual(r.inspect(0,row)['witnessed'],1)
        for edit in ('unsupported','wrong_route','not_moved'):
            x = deepcopy(row['physical'])
            if edit=='unsupported':
                x['window'][0] = '1'*10
            elif edit=='wrong_route':
                x['window'][1] = '1'+'0'*9
            else:
                x['events'][1][2] = None
            scores = r.inspect(0,dict(row,physical=x,replay=r.sha(r.encode(x))))
            self.assertEqual(scores['strict'],1)
            self.assertEqual(scores['witnessed'],0)

    def test_misbound(self):
        for bad in (dict(fixture(0),ticket=r.ticket(1)),dict(fixture(0),replay='d'*64)):
            with self.assertRaises(ValueError):
                r.inspect(0,bad)
        with self.assertRaises(ValueError):
            r.inspect(179,fixture(2))
