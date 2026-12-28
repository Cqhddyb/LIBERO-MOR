import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import plan190 as p
import run190 as r


class TestLowPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = p.locked()

    def test_complete_grid(self):
        self.assertEqual(self.roster[1],'ba80eb853ae6e9b383b5f0f753a876a894a003b333ef4dd04d50a97b35640474')
        indices = [i for s in range(-1,6) for i in p.slots(s)]
        self.assertEqual(sorted(indices),list(range(240)))
        self.assertEqual(sum(p.branch(self.roster,i)[0].budget for i in indices),89600)
        self.assertEqual(len({p.branch(self.roster,i)[0].scene_id for i in indices}),40)

    def test_scoring_vocabulary_never_replaces_task(self):
        for i in range(240):
            t,proof,tag = p.branch(self.roster,i)
            old = p.base.sim.Trial(t.recorder_scene_id,0,t.goal)
            self.assertEqual(t.prompt,old.prompt)
            self.assertEqual(t.scene.objects,old.scene.objects)
            self.assertNotEqual(t.scene_id,old.scene_id)
            self.assertNotEqual(old.key(budget=t.budget,**self.roster[0]['identity']),tag['key'])
            self.assertNotIn(t.scene_id,p.bank.SCENES)
            self.assertEqual(t.scene.start(0)['seed'],proof['seed'])

    def test_no_unverified_reset_or_probe(self):
        t,proof,_ = p.branch(self.roster,0)
        for args in ((t.scene_id,1,t.goal),(t.scene_id,0,t.goal,'zero'),(t.recorder_scene_id,0,t.goal)):
            with self.assertRaises(ValueError):
                p.low.LowTrial(*args)
        with self.assertRaises(ValueError):
            p.low.handover(t,None,None,dict(proof,seed=0))

    def test_rebinding_rejected(self):
        roster = copy.deepcopy(self.roster)
        roster[0]['starts'][0] = roster[0]['starts'][1]
        with self.assertRaises(ValueError):
            p.branch(roster,0)
        tag = p.branch(self.roster,0)[2]
        with self.assertRaises(ValueError):
            p.check(self.roster,0,dict(ticket=tag,exclusive_at_end=False,result={}))

    def test_no_retry_or_unverified_expansion(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(r.authorize(root,self.roster,-1,None),list(range(6)))
            with self.assertRaises(ValueError):
                r.authorize(root,self.roster,0,None)
            (root/p.branch(self.roster,0)[2]['key']).mkdir()
            with self.assertRaises(FileNotFoundError):
                r.authorize(root,self.roster,-1,None)
