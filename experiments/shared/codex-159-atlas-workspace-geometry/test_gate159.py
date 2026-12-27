import unittest

import gate159 as t
from gate159 import screen, LIMITS


class Screen(unittest.TestCase):
    def test_layout(self):
        jobs = t.locked()['jobs']
        self.assertEqual(len({j['key'] for j in jobs}),24)
        for k in range(8):
            group = jobs[3*k:3*k+3]
            self.assertEqual([j['room'] for j in group],list(t.ROOMS))
            self.assertEqual({j['seed'] for j in group},{159000+k})
            self.assertEqual({(j['cabinet'],j['layout'],j['repeat']) for j in group},{t.TRIPLES[k]})
        self.assertRaises(ValueError,t.report,[])
        self.assertRaises(ValueError,t.report,[{}]*23)

    def test_boundary(self):
        x = screen([-.16,.01,.001,-.005],LIMITS,[[0,1,-0.]], [0.], [])
        self.assertTrue(x['eligible'])
        self.assertEqual(x['margins'][0][0],0)
        self.assertEqual(x['margins'][1][1],0)
        self.assertEqual(x['margins'][3][0],0)

    def test_all_reasons(self):
        x = screen([-.161,.01,.001,2.11],LIMITS,[[-1,0,-.001],[0,2,-1e-11]], [.1,-1e-12], ['entity_contact'])
        self.assertEqual(x['outside'],[0,3])
        self.assertEqual(x['overlap'],[0,2])
        self.assertEqual(x['negative_background'],1)
        self.assertFalse(x['legacy_ok'])
        self.assertFalse(x['eligible'])
        self.assertEqual(len(x['reasons']),4)

    def test_unknown_inputs(self):
        for case in ([[-1,-1,.0]], [[-1,3,-.1]], [[0,1,float('nan')]], [[True,0,-1.]]):
            self.assertRaises(ValueError,screen,[0.]*4,LIMITS,case,[],[])
        self.assertRaises(ValueError,screen,[.0]*3,LIMITS,[],[],[])
        self.assertRaises(ValueError,screen,[.0]*4,LIMITS,[],[float('inf')],[])
        self.assertRaises(ValueError,screen,[.0]*4,[[1,0]]*4,[],[],[])

    def test_fixture_no_hidden_reposition(self):
        for s,job in t.roster():
            m,text = s.compile(t.ACTIONS)
            orig = t.geom.Inward(s.scene,s.layout,s.opened,s.knob_on)
            self.assertEqual(text,orig.compile(t.ACTIONS)[1])
            self.assertNotEqual(m['request_id'],orig.compile(t.ACTIONS)[0]['request_id'])
            self.assertEqual(job['bddl'],t.sha(text.encode()))
