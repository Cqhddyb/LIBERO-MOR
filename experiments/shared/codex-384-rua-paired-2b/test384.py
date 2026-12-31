from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import peer384 as p


class TestSmallPeer(unittest.TestCase):
    def test_no_cross_admission(self):
        wrong = p.read(p.old.HERE/'gate.json')
        with self.assertRaises(ValueError):
            p.qualify(wrong)
        synthetic = dict(wrong,snapshot=p.SNAPSHOT,code=[p.protocol()['worker'][n] for n in p.NAMES])
        self.assertEqual(p.qualify(synthetic),p.pin(synthetic))
        for field,change in [('text','not a JSON reply'),('images',['a'*64]),('generated',[0]*25)]:
            v = deepcopy(synthetic)
            for r in v['checks'][::2]:
                r[field] = change
            with self.assertRaises(ValueError):
                p.qualify(v)

    def test_isolated_package(self):
        src = p.package()
        self.assertEqual(set(src),{*p.NAMES,'snapshot.json'})
        for k in p.NAMES:
            compile(src[k],k,'exec')
        self.assertNotIn(p.base.MODEL.encode(),src['brain369.py'])
        self.assertNotIn('torch',sys.modules)
        self.assertNotIn('mujoco',sys.modules)


if __name__=='__main__':
    unittest.main()
