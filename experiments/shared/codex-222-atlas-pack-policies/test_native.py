from collections import deque
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import run222 as r
from run222 import p, metrics, scoring as api


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = p.locked()

    def test_complete_and_disjoint(self):
        plan,pin = self.roster
        self.assertEqual(pin,r.PLAN)
        ids = [i for s in range(-1,6) for i in p.ids(plan,s)]
        self.assertEqual(ids[:2],[0,17])
        self.assertEqual(sorted(ids),p.source.check()['summary']['accepted'])
        self.assertEqual(sum(x['prior_start'] is not None for x in plan['jobs']),32)
        keys = set()
        for name in p.POLICIES:
            for i in ids:
                scene,row,ticket = p.branch(self.roster,name,i)
                self.assertEqual(p.controls.r.signature(scene).objects,scene.objects)
                self.assertNotIn(ticket['key'],keys)
                self.assertEqual(len(row['proof']['rgb']),2)
                keys.add(ticket['key'])
        self.assertEqual(len(keys),148)
        self.assertRaises(ValueError,p.branch,self.roster,'tbd',47)
        self.assertRaises(ValueError,p.branch,self.roster,'unknown',0)
        self.assertRaises(ValueError,p.ids,plan,6)

    def test_identity_and_reset(self):
        a = deepcopy(self.roster)
        a[0]['jobs'][0]['bddl'] = a[0]['jobs'][1]['bddl']
        self.assertRaises(ValueError,p.branch,a,'molmo',0)
        scene,row,_ = p.branch(self.roster,'molmo',0)
        self.assertRaises(ValueError,r.handover,scene,dict(row,proof=dict(row['proof'],seed=0)),None,None)
        self.assertRaises(ValueError,r.check,self.roster,'molmo',0,{})

    def test_no_renewal(self):
        with TemporaryDirectory() as d:
            root = Path(d)/'fresh'
            with patch.object(r,'HERE',Path(d)):
                self.assertEqual(r.authorize(root,self.roster,'tbd',-1,None),[0,17])
                (Path(d)/'tbd-pilot.json').touch()
                self.assertRaises(ValueError,r.authorize,root,self.roster,'tbd',-1,None)
            self.assertRaises((ValueError,FileNotFoundError),r.authorize,root,self.roster,'tbd',0,None)
            (root/p.branch(self.roster,'tbd',0)[2]['key']).mkdir(parents=True)
            self.assertRaises(ValueError,r.authorize,root,self.roster,'tbd',-1,None)
            (root/'session-1').mkdir()
            self.assertRaises(ValueError,r.authorize,root,self.roster,'tbd',1,'unverified')

    def test_recount_controls_not_policy_trials(self):
        # Use the existing compact evidence, not another run of the robot.
        data = p.source.evidence()
        seen = []
        for i,control in enumerate(data):
            scene = p.source.run.job(i)['scene']
            x = api.score(scene,control['physical']['streams'],[83,363])
            seen.append(x)
        self.assertEqual(len(seen),82)
        self.assertEqual(sum(v['terminal']['strict'] for v in seen),75)
        self.assertEqual(sum(v['tolerant'] for v in seen),75)
        self.assertEqual(sum(v['supported_released'] for v in seen),74)
        self.assertTrue(seen[47]['terminal']['strict'])
        self.assertFalse(seen[47]['placed']['br']['end'])
        self.assertFalse(seen[48]['terminal']['goal_maintained'])


class Events(unittest.TestCase):
    def setUp(self):
        self.scene = p.pack.scene('coffee_table--basket--akita_black_bowl--porcelain_mug')
        self.a,self.b,self.plate,self.receiver,self.spare = map(p.bank.inst,self.scene.objects)
        self.atoms = dict(ar='0'*320+'3'*240,br='0'*100+'3'*460,ap='0'*560,bp='0'*560)
        self.fingers = {p.bank.inst(x):'0'*560 for x in self.scene.objects}
        self.fingers[self.a] = '0'*210+'3'*60+'0'*290
        self.fingers[self.b] = '0'*40+'3'*33+'0'*487
        self.other = dict(by_body={k:dict(contact_ticks=0,max_mm=0,max_deg=0,within_limits=True)
                                   for k in (self.plate,self.spare)},contact_ticks=0,minimal_effect=True)
        self.streams = dict(atoms=self.atoms,fingers=self.fingers,collateral=self.other)

    def score(self,segments=None):
        return api.score(self.scene.id,self.streams,[43,213] if segments is None else segments)

    def test_b_first(self):
        d = self.score()
        b = d['placed']['br']
        self.assertEqual((d['leader'],b['first'],b['after']['gap_ticks']),('br',110,0))
        self.assertTrue(d['first_pass'] and d['terminal']['strict20'])
        self.assertEqual(d['terminal']['strict_first'],330)
        self.assertTrue(d['supported_released'])

    def test_tie_and_missing(self):
        self.atoms['br'] = self.atoms['ar']
        self.assertEqual(self.score()['leader'],'tie')
        self.atoms['ar'] = self.atoms['br'] = '0'*551+'3'*9
        z = self.score()
        self.assertIsNone(z['leader'])
        self.assertIsNone(z['placed']['br']['after'])
        self.assertFalse(z['terminal']['strict'])
        self.atoms['br'] = '0'*550+'3'*10
        self.assertEqual(self.score()['placed']['br']['after']['observed'],0)

    def test_gap_is_not_an_automatic_drop(self):
        self.atoms['br'] = self.atoms['br'][:150]+'1'+'3'*409
        x = self.score()['placed']['br']
        self.assertTrue(x['end'] and x['after']['only_contact'])
        self.assertEqual(x['after']['first_gap'],151)
        self.fingers[self.b] = self.fingers[self.b][:330]+'333'+'0'*227
        self.atoms['br'] = self.atoms['br'][:-1]+'2'
        d = self.score([43,213,333])
        x = d['placed']['br']
        self.assertTrue(d['terminal']['endpoint_strict_loss'] and d['extra_close'] and d['regrasp'])
        self.assertTrue(all(x['after'][k] for k in ('predicate','direct_contact','finger')))
        self.assertFalse(x['end'] or x['after']['only_contact'])

    def test_brush_and_dislodged_object(self):
        self.fingers[self.spare] = '0'*559+'1'
        self.other['contact_ticks'] = self.other['by_body'][self.spare]['contact_ticks'] = 1
        v = self.score()
        self.assertTrue(v['light_contact'] and v['tolerant'])
        self.assertFalse(v['terminal']['strict'] or v['first_pass'])
        self.other['by_body'][self.spare].update(max_mm=11,within_limits=False)
        self.other['minimal_effect'] = False
        self.assertFalse(self.score()['tolerant'])
        self.assertRaises(ValueError,self.score,[3,5])
        self.assertRaises(ValueError,self.score,[True])

    def test_lockstep_charges_only_actual_calls(self):
        for chunk in (10,12):
            q = list(range(1,561,chunk))
            spans = [[(t-1)*10**8+100,t*10**8-5000] for t in q]
            raw = dict(wall_ns=[k*10**8 for k in range(561)],sim_s=[k/20 for k in range(561)],
                       requests_ns=spans,blocked_ns=spans)
            d = dict(query_ticks=q,clock=metrics.clock_report(raw,560,330),worker_ms_p50_p95=[10.,20.])
            api.validate_online(d,chunk,330)
            self.assertRaises(ValueError,api.validate_online,d,chunk,331)
            self.assertRaises(ValueError,api.validate_online,dict(d,query_ticks=q[:-1]),chunk,330)
            d['clock']['first_strict']['blocked_s'] = 0
            self.assertRaises(ValueError,api.validate_online,d,chunk,330)

    def test_no_predicates_or_private_state_reach_worker(self):
        class Worker:
            queue = deque()
            def predict(self,packet):
                self.last = packet
                return np.zeros((12,7),dtype=np.float32),0.5
        worker = Worker()
        keys = r.sim.channels(r.gate.contract(r.gate.adapter.INTERFACE))
        self.assertEqual(len(keys),5)
        self.assertTrue(callable(r.sim.atom_codes) and callable(r.sim.check_sim_healthy))
        obs = dict.fromkeys(keys,1)
        obs.update(objects=2,success=True,predicates=['debug'])
        ticks,ms = [],[]
        for t in range(1,561):
            r.command(worker,keys,obs,'pack both',metrics.EpisodeClock(),t,ticks,ms)
        self.assertEqual(worker.last,dict(dict.fromkeys(keys,1),instruction='pack both'))
        self.assertEqual(ticks,list(range(1,561,12)))
        self.assertEqual(len(ms),47)
        self.assertEqual(len(worker.queue),4)

    def test_receipt_duration_and_binding(self):
        plan = p.locked()
        s,_,tag = p.branch(plan,'molmo',0)
        self.assertEqual(self.scene.id,s.id)
        calls = list(range(1,561,10))
        spans = [[(t-1)*10**8+1,t*10**8-1] for t in calls]
        raw = dict(wall_ns=[k*10**8 for k in range(561)],sim_s=[k/20 for k in range(561)],
                   requests_ns=spans,blocked_ns=spans)
        online = dict(query_ticks=calls,clock=metrics.clock_report(raw,560,330),worker_ms_p50_p95=[1.,2.])
        x = dict(commands='1'*64,states='2'*64,end='3'*64,streams=self.streams,close_segments=[43,213])
        doc = dict(ticket=tag,physical=x,online=online,hardware='4'*64,exclusive_at_end=True,replay=p.sha(p.encode(x)))
        self.assertEqual(r.check(plan,'molmo',0,doc),self.score())
        self.assertRaises(ValueError,r.check,plan,'tbd',0,doc)
        self.assertRaises(ValueError,r.check,plan,'molmo',0,dict(doc,exclusive_at_end=False))
        self.assertRaises(ValueError,r.check,plan,'molmo',0,dict(doc,replay='5'*64))
        doc['online']['clock']['full']['blocked_s'] = 0
        self.assertRaises(ValueError,r.check,plan,'molmo',0,doc)
