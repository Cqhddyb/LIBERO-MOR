from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import remaining501 as r


class Interrupted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = r.read(r.HERE/'plan.json')

    def test_subset(self):
        order = r.lanes(self.p)
        for op,expected in [('verify',list(range(5))+list(range(6,64))),('write',list(range(6,64)))]:
            self.assertEqual([i for s in order if s['action']==op for i in s['positions']],expected)
        for lane in order:
            self.assertLessEqual(len(lane['positions']),2 if lane['action']=='write' else 8)

    def test_reorder_or_substitute(self):
        for action in ['repeat','swap','omit']:
            p = deepcopy(self.p)
            if action=='repeat':
                p['jobs'][6] = p['jobs'][5]
            if action=='swap':
                p['jobs'][5:7] = reversed(p['jobs'][5:7])
            if action=='omit':
                p['jobs'].pop(5)
            with self.assertRaises(ValueError):
                r.lanes(p)

    def test_foreign_occupation(self):
        with TemporaryDirectory() as tmp:
            roots = [Path(tmp).resolve()/k for k in 'ab']
            for root in roots:
                root.mkdir()
            j = self.p['jobs'][6]
            r.front.owners(roots,j,'unused')
            for key in r.bank.keyset(j):
                for root in roots:
                    (root/key).mkdir()
                    with self.assertRaises(ValueError):
                        r.front.owners(roots,j,'unused')
                    (root/key).rmdir()

    def test_unknown_never_issued(self):
        q = r.read(r.HERE/'interruption.json')
        self.assertEqual(r.digest(q),r.ORIGINAL)
        self.assertEqual([x['state'] for x in q['slots']],r.front.partition(self.p))
        self.assertEqual(q['slots'][5]['ids'][0],r.front.MISSING)
        self.assertIsNone(q['complete_score'])


if __name__=='__main__':
    unittest.main()
