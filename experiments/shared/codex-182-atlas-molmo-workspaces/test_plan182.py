from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import plan182 as p
import run174 as run


class Branches(unittest.TestCase):
    def test_plan(self):
        spec,jobs,pairs,pin = p.locked()
        self.assertEqual(pin,'cbe7da25591bdacbe277cc078f6f452434f0b0f82f1445c82da52c9afba5539c')
        self.assertEqual(run.select_panel(174).locked()[3],p.FIRST)
        self.assertIs(run.select_panel(182),p)
        self.assertEqual(len(pairs),76)
        other = p.source.gate.locked()[0]['jobs']
        prior = p.source.locked()[0]
        for i,(key,(t,budget,proof)) in enumerate(jobs):
            job = other[prior['admitted'][i//6]]
            self.assertEqual(p.ticket(i)['key'],key)
            self.assertEqual(t.key(budget=budget,**prior['identity']),job['keys'][t.goal])
            self.assertEqual((t.scene_id,t.init,proof['profile']),(job['scene'],job['init'],p.PROFILE))
            self.assertEqual(budget,280 if i%6<4 else 560)

    def test_shards(self):
        groups = [p.slots(i) for i in range(-1,8)]
        self.assertEqual([len(g) for g in groups],[6]+[60]*3+[54]*5)
        self.assertEqual(sorted(sum(groups,[])),list(range(456)))
        for g in groups:
            self.assertEqual(6*len({i//6 for i in g}),len(g))
        for i in (-2,8,True):
            with self.assertRaises(ValueError):
                p.slots(i)

    def test_unresolved_or_wrong_panel(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(run.authorize(root,-1,None,p),list(range(6)))
            with self.assertRaises(FileNotFoundError):
                run.authorize(root,0,'missing',p)
            path = root/p.ticket(0)['key']
            path.mkdir()
            p.save(path/'attempt.json',p.ticket(0))
            with self.assertRaises(FileNotFoundError):
                run.authorize(root,-1,None,p)
            with self.assertRaises(ValueError):
                p.check(0,dict(ticket=p.reference.ticket(0),result={},exclusive_at_end=True))
            with self.assertRaises(ValueError):
                run.select_panel(177)
