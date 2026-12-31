from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import peer397 as p
from test_peer393 import mock


class Gate(unittest.TestCase):
    def test_worker(self):
        self.assertNotEqual(p.lock(),p.PROTOCOL)
        a,b = p.src.package(),p.package()
        self.assertEqual(set(a),set(b))
        self.assertEqual({k for k in a if a[k]!=b[k]},{'brain369.py','snapshot.json'})
        self.assertIn(p.SNAPSHOT.encode(),b['brain369.py'])
        self.assertRaises(ValueError,p.unique,[('same',1),('same',1)])

    def test_qualification(self):
        sample = mock()
        self.assertRaises(ValueError,p.qualify,sample)
        self.assertRaises(ValueError,p.qualify,p.read(p.PREV/'gate.json'))
        sample['snapshot'] = p.SNAPSHOT
        sample['code'] = [p.sha(p.package()[n]) for n in p.src.NAMES]
        self.assertEqual(p.qualify(sample),p.pin(sample))
        for k,b in [('generated',[1]),('text','{"feedback":0}'),('length',True)]:
            bad = deepcopy(sample)
            bad['checks'][-1][k] = b
            self.assertRaises(ValueError,p.qualify,bad)


if __name__=='__main__':
    unittest.main()
