from copy import deepcopy
from pathlib import Path
import unittest

import exam150 as e

PILOT = 'bb32a1d274432c1458707eb9a1aeb02f691eb288202eee4030d28a4023bb3d13'
PHYSICS = 'd334c6afcce58a8bba1dffe2fa85fdb6ff2e4c59c47aba15ef665167635aaed6'


class Pilot(unittest.TestCase):
    def setUp(self):
        self.doc = e.skill.read(Path(__file__).with_name('pilot.json'))

    def test_pilot(self):
        self.assertEqual(e.sha(e.encode(self.doc)),PILOT)
        self.assertEqual(e.verify(self.doc,0),PHYSICS)
        self.assertRaises(ValueError,e.verify,self.doc,4)
        rows = [item['physics']['primary'] for item in self.doc['rows']]
        self.assertEqual([p['final']['choice'] for p in rows],[None,'DONE','FAILED',None])
        self.assertEqual([p['captures'] for p in rows],[170,58,58,170])
        self.assertEqual(sum(p['returns'] for p in rows),112)
        self.assertEqual(sum(len(p['calls']) for p in rows),8)

    def test_tampering(self):
        for patch in (dict(reference=1),dict(direct=20),dict(captures=58),dict(returns=27),dict(decision=None),
                      dict(ticks=279),dict(end='terminal_received'),dict(extra='label')):
            bad = deepcopy(self.doc)
            bad['rows'][0]['physics']['primary'].update(patch)
            self.assertRaises(ValueError,e.verify,bad,0)
        p = self.doc['rows'][0]['physics']['primary']
        p['final']['choice'] = 'DONE'
        self.assertRaises(ValueError,e.verify,self.doc,0)

    def test_two_sided_proof(self):
        self.doc['rows'][1]['queries'][0]['reply']['choice'] = 'RETRY'
        self.assertRaises(ValueError,e.verify,self.doc,0)
        self.setUp()
        self.doc['rows'][1]['physics']['replay']['arms'][0]['prefix']['states'] = '0'*64
        self.assertRaises(ValueError,e.verify,self.doc,0)


if __name__=='__main__':
    unittest.main()
