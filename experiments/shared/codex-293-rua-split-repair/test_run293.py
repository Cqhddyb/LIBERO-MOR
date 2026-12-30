from copy import deepcopy
import unittest
import numpy as np
import run293 as r
from run293 import score as c


class Crossed(unittest.TestCase):
    def test_roster(self):
        jobs = r.roster()
        self.assertEqual(c.pin(jobs),'b92c61ef2a1976fc96001f678653f2873973d2f25b1c9be90f79d0d22e365508')
        self.assertEqual(len({j['handback'] for j in jobs}),300)
        self.assertEqual(len({j['reset'] for j in jobs}),150)
        self.assertEqual(r.order('pilot')['ids']+r.order('rest',c.pin(jobs))['ids'],list(range(1200)))
        for phase,seal in (('pilot',c.pin(jobs)),('rest',None),('rest','0'*64),('partial',None)):
            self.assertRaises(ValueError,r.order,phase,seal)

    def test_sparse_source_slots(self):
        import audit293
        slots = audit293.admitted()
        self.assertEqual(slots,[t['slot'] for t in r.roster()[::8]])
        self.assertEqual(slots[39],40)
        self.assertNotIn(85,slots)
        self.assertEqual(slots[-1],178)

    def test_no_answer_oracle(self):
        for k in (0,4):
            a,b = c.GOALS[::1 if not k else -1]
            self.assertEqual([r.assignment(t) for t in r.roster()[k:k+4]],[(None,a),(None,b),(b,a),(b,b)])

    def test_hold(self):
        u = np.tile(r.WAIT,(840,1))
        u[:280,-1] = r.GRIP
        t = r.roster()[0]
        self.assertEqual(r.modes(t,u),['prefix','idle','unsupported'])
        self.assertEqual(r.modes(r.roster()[2],u),['prefix','unsupported','unsupported'])
        for altered in (u[:-1],u.astype('f8'),np.zeros_like(u)):
            self.assertRaises(ValueError,r.modes,t,altered)
        u[500,0] = .001
        self.assertRaises(ValueError,r.modes,t,u)

    def setUp(self):
        self.obj = list('abprd')
        self.s = dict(atoms=dict.fromkeys(c.ATOMS,'0'*840),fingers=dict.fromkeys(self.obj,'0'*840),
                      collateral=dict(contact_ticks=0,minimal_effect=True,by_body=dict(d=dict(
                          contact_ticks=0,max_mm=0,max_deg=0,within_limits=True))))
        self.s['atoms'].update(ar='0'*270+'3'*10+'0'*560,ap='0'*550+'3'*290,br='0'*810+'3'*30)

    def read(self):
        return c.rescore('ap-br',self.s,self.obj)

    def test_lookback(self):
        f = self.read()
        self.assertEqual((f['start'],f['a560'],f['a840'],f['strict'],f['strict20'],f['first_strict']),
                         ('wrong_bin',True,True,True,True,820))
        self.s['atoms']['br'] = '0'*811+'3'*29
        self.assertIsNone(self.read()['strict20'])
        self.s['fingers']['b'] = '0'*839+'1'
        self.assertTrue(self.read()['lost'])
        self.assertFalse(self.read()['strict'])
        self.s['fingers']['a'] = '0'*279+'1'+'0'*560
        self.assertEqual(self.read()['start'],'unconfirmed')

    def test_not_native(self):
        self.assertFalse(c.rescore('ar-bp',self.s,self.obj)['strict'])
        self.s['atoms']['ap'] = '3'*840
        self.assertEqual(self.read()['start'],'ambiguous')
        self.assertRaises(ValueError,c.rescore,'ap-bp',self.s,self.obj)
        self.s['fingers']['d'] = '0'*839
        self.assertRaises(ValueError,self.read)

    def test_collateral(self):
        self.s['fingers']['d'] = '333'+'0'*837
        self.assertRaises(ValueError,self.read)
        b = self.s['collateral']
        b['contact_ticks'] = b['by_body']['d']['contact_ticks'] = 3
        b['minimal_effect'] = False
        self.assertTrue(self.read()['other_run3'])
        self.assertFalse(self.read()['minimal_effect'])

    def test_future_may_not_change_past(self):
        records = []
        for i,t in enumerate(r.roster()[:4]):
            data = dict(commands=[t['source']['prefix'],'2'*64,'3'*64],states=['4'*64]*3,
                        ends=[t['handback'],'5'*64,'6'*64],streams=deepcopy(self.s),sim_us=42_000_000,
                        modes=['prefix','idle' if i<2 else 'move','move'],events=[[None]*3]*3)
            row = dict(ticket=t,physical=data,replay=c.pin(data),elapsed_ns=[1,2,3])
            c.verify(t,row,self.obj,data)
            records.append(row)
        self.assertTrue(c.crossed(records))
        self.assertRaises(ValueError,c.crossed,records[1:])
        data['states'][2] = '7'*64
        self.assertTrue(c.crossed(records))
        self.assertRaises(ValueError,c.verify,t,row,self.obj,data)
        data['states'][1] = '7'*64
        self.assertRaises(ValueError,c.crossed,records)


if __name__=='__main__':
    unittest.main()
