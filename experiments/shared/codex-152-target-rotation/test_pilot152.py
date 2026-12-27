import unittest
from copy import deepcopy
from hashlib import sha256

import evaluate152 as e

PILOT = 'ef7f4661e239f1b18f5dfd10b5ae6f5134822ca7d9984f0b30c56b08ff195480'


class RealPilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = e.p.read(e.p.HERE/'pilot.json')

    def test_real_pilot(self):
        self.assertEqual(e.pilots(self.docs),PILOT)
        self.assertRaises(ValueError,e.pilots,self.docs[::-1])
        for r in self.docs:
            a,b = r['rows']
            self.assertEqual(a['state8'],b['state8'])
            self.assertEqual(a['handover'],b['handover'])

    def test_not_just_checksums(self):
        for key,value in [('cpu',False),('horizon',234),('key',[0,40,'original','B']),
                          ('handover',e.digest('other')),('state8',e.digest('other'))]:
            changed = deepcopy(self.docs[0])
            changed['rows'][0][key] = value
            changed['ledger'] = sha256(e.ledger(changed['rows'])).hexdigest()
            self.assertRaises(ValueError,e.verify,changed,0,-1)


if __name__=='__main__':
    unittest.main()
