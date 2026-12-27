import tempfile
import unittest
from pathlib import Path
import exam131 as e


class Protocol(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(e.checked(), '4f10c710200df4fb5e2000d544ae6a5573439ea25a1667163ecca3644537c6db')
        self.assertEqual(len({case.key for case in e.PLAN}), 40)
        for i in range(5):
            cases = e.PLAN[8*i:8*i+8]
            self.assertEqual({c.init for c in cases}, {i})
            self.assertEqual({(c.goal,c.fault) for c in cases},
                             {(g,f) for g in ('ap','ar','bp','br') for f in (True,False)})
            self.assertTrue(all(c.trial.scene == e.skill.SCENE for c in cases))

    def test_no_update_or_fault_leak(self):
        for i in range(0,40,4):
            group = e.PLAN[i:i+4]
            self.assertEqual(len({e.encode(c.meta([],0.5)) for c in group}),1)
            self.assertEqual(len({e.encode(c.meta(['PUDDING'],0.5)) for c in group}),2)
            for a,b in zip(group[::2],group[1::2]):
                for k in range(4):
                    self.assertEqual(a.meta(['PUDDING','PLATE','RETRY'][:k],0.2),
                                     b.meta(['PUDDING','PLATE','RETRY'][:k],0.2))

    def test_pending_never_reissued(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'00.pending').touch()
            with self.assertRaisesRegex(ValueError,'unsettled'):
                e.run(root,[],[],4)

    def test_pilot_required(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'execution range'):
                e.run(Path(d),[],[],40)

    def test_profile_collision(self):
        a = e.PLAN[0]
        b = e.room.Case(a.init,a.item,a.switch,a.fault,'literal')
        self.assertNotEqual(a.key,b.key)
        self.assertNotIn(b.key,e.room.HELLO['keys'])


if __name__=='__main__':
    unittest.main()
