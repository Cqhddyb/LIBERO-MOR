"""No simulated rollouts: only the two permitted BDDL coordinate changes and old evidence."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import read400 as a
from read400 import task, narrow


class TestClearance(unittest.TestCase):
    def test_only_side_regions_change(self):
        for i in range(64):
            for j in (0,1):
                before,x = narrow.task.generate(i,j)
                after,y = task.generate(i,j)
                self.assertEqual(y.count('\n'),x.count('\n'))
                changed = [p for p,q in zip(x.splitlines(),y.splitlines(),strict=True) if p!=q]
                self.assertEqual(len(changed),2)
                for obj,line in zip(before['items'][:2],changed,strict=True):
                    self.assertIn('(slot_'+obj+' ',line)
                    f = before['zones_mm']['slot_'+obj]
                    g = after['zones_mm']['slot_'+obj]
                    self.assertEqual(f[::2],g[::2])
                    self.assertEqual(abs(g[1]),215)
                    self.assertEqual(abs(f[1]-g[1]),75)
                    f[1] = g[1]
                for k in ('request','bddl'):
                    self.assertNotEqual(before.pop(k),after.pop(k))
                self.assertEqual(before,after)

    def test_judge_is_unmodified(self):
        self.assertIs(task.score,narrow.task.score)
        self.assertIs(a.recount_arm,narrow.recount_arm)
        self.assertIs(a.screen,narrow.screen)
        self.assertEqual((task.TICKS,task.WALL_NS),(280,120_000_000_000))
        for i,j in ((True,0),(0,True),(64,0),(-1,0),(0,2)):
            self.assertRaises(ValueError,task.generate,i,j)

    def test_keys_are_new(self):
        self.assertEqual(len(a.plan()['groups']),64)
        docs = narrow.verify('pilot')['records']
        for doc in docs:
            idx = doc['index']
            self.assertRaises(ValueError,a.assess,doc,idx,a.BASE)
            self.assertRaises(ValueError,a.compare,[doc],[narrow.assess(doc,idx,a.BASE)])

    def test_comparison_is_not_imputed(self):
        self.assertEqual(a.compare([{}],[dict(index=1)]),[])
        self.assertEqual(a.PILOT,(0,21,42,63))
        self.assertEqual(len(a.PHASES['tail']),60)


if __name__ == '__main__':
    unittest.main()
