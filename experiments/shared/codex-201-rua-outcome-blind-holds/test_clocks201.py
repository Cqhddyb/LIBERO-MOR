from copy import deepcopy
import unittest

import clocks201 as c
from clocks201 import handoff as h, p, encode, sha


class ClockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = {s:v for s,v in h.card.load().items() if s<6}
        cls.prior = h.card.unpack(cls.parts)[1]
        cls.clock = cls.parts[-1][0]['clock']['full']
        cls.grant = h.contract(6)
        # Ticket-only fixtures. These cannot pass the physical verifier.
        cls.rows = [dict(ticket=t) for t in cls.grant['tickets']]
        cls.args = dict(source=cls.grant,destination=cls.grant,
                        assigned=dict(roster=h.run.PLAN,slots=p.slots(6)),completed=sha(encode(cls.rows)))

    def test_source_and_destination(self):
        self.assertEqual(c.readback(6,self.rows,**self.args)['source'],sha(encode(self.grant)))
        for field in self.args:
            self.assertRaises(ValueError,c.readback,6,self.rows,**dict(self.args,**{field:None}))
        self.assertRaises(ValueError,c.readback,6,self.rows[::-1],**self.args)

    def test_route_requires_complete_prior_and_readback(self):
        tag = c.readback(6,self.rows,**self.args)
        parts = {**self.parts,6:self.rows}
        pins = dict(self.prior,**{'6':self.args['completed']})
        self.assertEqual(c.check_routes(parts,pins,{6:tag})['readbacks'],{'6':sha(encode(tag))})
        self.assertRaises(ValueError,c.check_routes,parts,pins,{})
        self.assertRaises(ValueError,c.check_routes,parts,{'6':pins['6']},{6:tag})
        self.assertRaises(ValueError,c.check_routes,parts,pins,{6:dict(tag,destination='0'*64)})
        self.assertRaises(ValueError,c.check_routes,{**self.parts,7:self.rows},pins,{7:tag})
        self.assertRaises(ValueError,c.check_routes,self.parts,dict(self.prior,**{'1':'unbound'}),{})

    def test_false_time_claims(self):
        self.assertEqual(c.sample(self.clock)['ticks'],560)
        for field,x in [('ticks',280),('wall_s',float('inf')),('sim_s',14),('sim_per_wall',0),
                        ('wall_minus_sim_s',0),('nonblocking_inflight_s',0.1),('blocked_s',True),
                        ('complete_calls',1),('request_sum_s',1),('p95_ms',0)]:
            self.assertRaises(ValueError,c.sample,dict(self.clock,**{field:x}))

    def test_no_pooling_or_rebilling(self):
        i,j = p.slots(-1)[0],p.slots(6)[0]
        docs = {k:dict(ticket=p.ticket(k),clock=dict(full=deepcopy(self.clock))) for k in (i,j)}
        t = docs[j]['clock']['full']
        t['wall_s'] *= 2
        t.update(sim_per_wall=t['sim_s']/t['wall_s'],wall_minus_sim_s=t['wall_s']-t['sim_s'])
        ok = {k:dict(status='new_hold') for k in docs}
        ok[135],ok[24] = dict(status='prior_hold'),dict(status='prior_return')
        self.assertRaises(ValueError,c.split,docs,ok,dict(readbacks={}))
        z = c.split(docs,ok,dict(readbacks={'6':'test'}))
        self.assertEqual(set(z),{'original','screened_secondary'})
        for v in z.values():
            self.assertEqual((v['n'],v['ticks'],v['complete_calls']),(1,560,0))
        self.assertEqual(z['screened_secondary']['wall_s'],2*z['original']['wall_s'])

    def test_final_readback_requires_the_distinct_receiver(self):
        grant = h.contract(8)
        rows = [dict(ticket=t) for t in grant['tickets']]
        args = dict(source=grant,destination=grant,assigned=dict(roster=h.run.PLAN,slots=p.slots(8)),
                    completed=sha(encode(rows)))
        for route in (None,'original','screened_secondary'):
            self.assertRaises(ValueError,c.readback,8,rows,receiver=route,**args)
        self.assertRaises(ValueError,c.readback,6,self.rows,receiver=c.ORIGIN_RETURN,**self.args)
        tag = c.readback(8,rows,receiver=c.ORIGIN_RETURN,**args)
        self.assertEqual((tag['schema'],tag['receiver']),('hold-route-readback-v2','screened_origin_return'))

    def test_origin_return_is_not_billed_to_either_earlier_group(self):
        slots = [next(i for i in p.slots(s) if p.ticket(i)['mode']=='hold') for s in (-1,6,8)]
        docs = {k:dict(ticket=p.ticket(k),clock=dict(full=self.clock)) for k in slots}
        use = {k:dict(status='new_hold') for k in slots}
        use[41] = dict(status='prior_hold')
        proof = dict(interrupted7=c.stop.PIN,readbacks={'6':'a','8':'b'},receiver8=c.ORIGIN_RETURN)
        groups = c.split(docs,use,proof)
        self.assertEqual({k:v['n'] for k,v in groups.items()},
                         {'original':1,'screened_secondary':1,'screened_origin_return':1})
        for invalid in (dict(proof,receiver8='original'),dict(proof,readbacks={'6':'a'}),
                        dict(readbacks=proof['readbacks'],interrupted7=c.stop.PIN)):
            self.assertRaises(ValueError,c.split,docs,use,invalid)
