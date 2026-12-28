import unittest

import numpy as np

import run197 as r
from run197 import host, p


def obs(n):
    return dict(frame=n,robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),robot0_gripper_qpos=np.zeros(2))


class Reoffer(unittest.TestCase):
    def setUp(self):
        self.history = np.zeros((280,7),dtype=np.float32)
        self.history[-1,6] = -.375
        self.seen = []
        self.gates = []
        self.queries = []

    def step(self,u):
        self.seen.append(u)
        return obs(len(self.seen))

    def boundary(self):
        self.gates.append(len(self.seen))

    def predict(self,o,text):
        self.assertEqual(text,'original')
        self.assertEqual(self.gates,[280])
        self.queries.append(o['frame'])
        return 'a'*64,np.full((10,7),o['frame']/560,dtype=np.float32)

    def test_all_sources_and_reuse(self):
        doc,pin = p.locked()
        self.assertEqual(pin,'2f52bd00f0ef9440ec6b0735936ccc211389a04561ae1b234cd4306b7111f33b')
        slots = [i for s in range(-1,p.SHARDS) for i in p.slots(s)]
        self.assertEqual(sorted(slots),[i for i in range(96) if i not in (50,90)])
        for i in (50,90):
            self.assertRaises(ValueError,p.ticket,i)
        self.assertEqual(len({x['reset'] for x in doc['anchors']}),23)
        self.assertEqual(sum(x['matched_origin'] for x in doc['anchors']),32)

    def test_hold_no_inference(self):
        a,w = host.execute('original',obs(0),self.step,self.history,'hold',self.boundary)
        self.assertEqual((self.gates,w['queries'],w['direct']),([280],[],28))
        self.assertFalse(a[280:,:6].any())
        self.assertEqual(a[280:,6].tobytes(),280*self.history[-1,6].tobytes())

    def test_renewed_observation(self):
        a,w = host.execute('original',obs(0),self.step,self.history,'retry',self.boundary,self.predict)
        self.assertEqual(a[:280].tobytes(),self.history.tobytes())
        self.assertEqual(self.queries,list(range(280,560,10)))
        self.assertEqual(a.tobytes(),np.stack(self.seen).tobytes())
        self.assertEqual((w['grants'],w['direct']),(56,0))
        w['queries'][0]['frame'] = 270
        self.assertRaises(ValueError,host.verify,w,'retry',host.digest(self.history))

    def test_no_resend_or_prediction_on_mismatch(self):
        def fail():
            raise ValueError('bad anchor')
        self.assertRaises(ValueError,host.execute,'original',obs(0),self.step,self.history,'retry',fail,self.predict)
        self.assertEqual((len(self.seen),self.queries),(280,[]))

    def test_single_judgment_uses_all_contacts_not_dual_label(self):
        x = dict(endpoint=dict(predicates={'ap':True},supported={'ap':False}),
                 process=dict(terminal=dict(horizon=560,strict=False,terminal_contact_steps={})))
        self.assertEqual(p.outcome(x,'ap'),dict(strict=True,supported=False))
        x['process']['terminal']['terminal_contact_steps'] = {'other':1}
        self.assertFalse(p.outcome(x,'ap')['strict'])

    def test_first_receipt_reader_and_no_reissue(self):
        d = p.read(p.HERE/'first_hold.json')
        self.assertEqual(p.sha(p.encode(d)),r.FIRST)
        self.assertEqual(p.check(0,d)['strict'],d['physical']['process']['terminal']['strict'])
        self.assertRaises(ValueError,r.remaining,-1)
        self.assertEqual(sorted(i for s in range(8) for i in r.remaining(s)),
                         [i for i in range(96) if i not in (0,1,2,3,50,90)])
        self.assertRaises(ValueError,r.run_one,None,0,None,None,None,None)
        d['physical']['endpoint']['window'][0] = 'a'*10
        d['replay'] = p.sha(p.encode(d['physical']))
        self.assertRaises(ValueError,p.check,0,d)

    def test_long_single_does_not_relax_native_clock(self):
        docs = p.read(p.HERE/'pilot.json')
        self.assertEqual(p.sha(p.encode(docs)),r.PILOT)
        for i,d in enumerate(docs):
            p.check(i,d)
            self.assertRaises(ValueError,r.run_one,None,i,None,None,None,None)
        t = p.task(1)[0]
        self.assertIn(307,docs[3]['physical']['process']['close_segments'])
        self.assertRaises(ValueError,p.controls.p.components.events,t,docs[3])
        docs[3]['physical']['process']['close_segments'][-1] = 561
        self.assertRaises(ValueError,p.controls.p.components.reoffer_events,t,docs[3])
