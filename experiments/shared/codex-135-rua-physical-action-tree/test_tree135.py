from pathlib import Path
import tempfile
from copy import deepcopy
import unittest

import numpy as np

import card135 as c
import freeze135 as f
import physics135 as r


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = f.checked()
        cls.jobs = cls.spec['jobs']

    def test_roster(self):
        self.assertEqual(f.sha(f.encode(self.spec)+b'\n'),r.ROSTER)
        self.assertEqual(len(self.jobs),80)
        self.assertEqual(sum(j['existing'] for j in self.jobs),55)
        self.assertEqual(len({k for j in self.jobs for k in c.ancestors(j)}),135)
        self.assertEqual(sum(map(len,f.prior().values())),90)

    def test_boundaries(self):
        a,b,d = [c.ancestors(self.jobs[i]) for i in [0,1,2]]
        self.assertEqual(a[:3],b[:3])
        self.assertNotEqual(a[3],b[3])
        self.assertEqual(a[:2],d[:2])
        self.assertNotEqual(a[2],d[2])
        self.assertEqual(a[1],c.ancestors(self.jobs[4])[1])
        self.assertNotEqual(a[1],c.ancestors(self.jobs[8])[1])

    def test_missing_uses_same_240(self):
        for n,j in enumerate(self.jobs):
            if not j['existing']:
                self.assertEqual(j['prefixes'],self.jobs[n^1]['prefixes'])
                self.assertEqual(j['tape'],self.jobs[n^1]['tape'])
                self.assertTrue(self.jobs[n^1]['existing'])

    def test_reuse_not_resubmit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root/'k'
            path.mkdir()
            x = np.zeros((280,7),dtype='<f4')
            np.save(path/'requested.npy',x)
            item = dict(tape=dict(kind='changed',folder='k',sha256=r.command_hash(x)),existing=False)
            self.assertEqual(len(r.read_tape(item,{'changed':[root]})),240)
            self.assertEqual(len(r.read_tape(dict(item,existing=True),{'changed':[root]})),280)
            with self.assertRaises(ValueError):
                r.read_tape(item,{'changed':[root,root]})
            item['tape']['sha256'] = '0'*64
            with self.assertRaises(ValueError):
                r.read_tape(item,{'changed':[root]})

    def test_no_future_information(self):
        _,leaves = c.checked()
        subset = deepcopy(leaves[:4])
        subset[1]['views'][1]['rgb'][0] = '0'*64
        with self.assertRaises(ValueError):
            c.validate(self.spec,subset)

    def test_missing_observer(self):
        _,leaves = c.checked()
        item = deepcopy(leaves[0])
        del item['physical']['outcomes']['bp']
        with self.assertRaises(ValueError):
            c.verify(self.jobs[0],item)

    def test_contact_tamper(self):
        _,leaves = c.checked()
        item = deepcopy(leaves[0])
        item['physical']['outcomes']['br']['target_mask'] = 3
        with self.assertRaises(ValueError):
            c.verify(self.jobs[0],item)

    def test_replay_and_reference(self):
        card,leaves = c.checked()
        self.assertEqual(card['nodes_by_depth'],[5,10,40,80])
        self.assertEqual(card['goal_observers'],320)
        self.assertEqual(card['prior_bindings'],90)
        item = deepcopy(leaves[-1])
        item['replay'] = '0'*64
        with self.assertRaises(ValueError):
            c.verify(self.jobs[-1],item)

    def test_partial_no_score(self):
        with self.assertRaises(ValueError):
            c.report([{}]*4)


if __name__=='__main__':
    unittest.main()
