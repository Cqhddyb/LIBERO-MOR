"""Counterfactual controls only; no rendering, inference, motion or physical scoring."""
from copy import deepcopy
import unittest
import numpy as np
import run282 as r
from run282 import api,check


class TestSwap(unittest.TestCase):
    def test_identity(self):
        data = r.plan.build()
        self.assertEqual(check.pin(data),r.PLAN)
        self.assertEqual(len(r.registry()),151)
        self.assertEqual(len({j['key'] for j in data['jobs']}),604)
        for j in data['jobs']:
            a = api.square.SCENES[j['scene']]
            b = api.SCENES[j['scene']]
            x,p = a.compile(0,j['goal'])
            y,q = b.compile(0,j['goal'])
            self.assertEqual(x['seed'],y['seed'])
            self.assertEqual(x['instruction'],y['instruction'])
            self.assertEqual(x['predicates'],y['predicates'])
            self.assertEqual(x['slots_mm'][a.a],y['slots_mm'][a.b])
            self.assertEqual(x['slots_mm'][a.b],y['slots_mm'][a.a])
            self.assertEqual(sum(l!=m for l,m in zip(p.splitlines(),q.splitlines(),strict=True)),2)

    def test_orders(self):
        pilot = r.order('pilot',None,check.pin(1))
        self.assertEqual(pilot['ids'],list(range(4)))
        rest = r.order('rest',check.pin(2),check.pin(1))
        self.assertEqual(pilot['ids']+rest['ids'],list(r.registry()))
        for args in [('rest',None,check.pin(1)),('pilot',None,None),('pilot',check.pin(2),check.pin(1))]:
            with self.assertRaises(ValueError):
                r.order(*args)

    def test_exact_moment_boundary(self):
        mask = np.full((256,256,2),-1,dtype=np.int32)
        mask[200:220,8] = [1,5]
        mask[0:30,24] = [0,5]
        mask[1,55] = [1,4]
        owners = np.array([1,0],dtype=np.int32)
        area = [20,30,0,0,0]
        sums = r.moments(mask,owners,area)
        self.assertEqual(sums,[160,720])
        self.assertEqual(api.orientation(area,sums),1)
        self.assertEqual(api.orientation(area,[160,719]),0)
        self.assertEqual(api.orientation(area,[480,240]),-1)
        with self.assertRaises(ValueError):
            r.moments(mask,owners,[19,30,0,0,0])
        with self.assertRaises(ValueError):
            api.orientation(area,[9000,60])

    def test_word_order_shortcut(self):
        choices = {g:[api.route(g,1)]*2 for g in api.square.GOALS}
        result = api.score([[1,-1]],[choices])
        self.assertEqual(result['selected_correct'],6)
        self.assertEqual(result['by_goal']['split']['both'],0)
        self.assertEqual(result['by_goal']['shared']['both'],2)
        self.assertEqual(result['all_eight'],0)
        self.assertIsNone(result['physical_success'])
        self.assertEqual(api.route('ap-br',-1),'BT')
        self.assertEqual(api.route('ar-bp',-1),'TB')

    def test_no_extra_credit(self):
        choices = {g:[api.route(g,d) for d in (-1,1)] for g in api.square.GOALS}
        self.assertEqual(api.score([[-1,1]],[choices])['all_eight'],1)
        choices['ar-bp'][1] = 'INVALID'
        got = api.score([[-1,1]],[choices])
        self.assertEqual((got['selected_correct'],got['all_eight'],got['by_goal']['split']['invalid']),(7,0,1))
        for pair in [[1,1],[0,0],[True,-1]]:
            with self.assertRaises(ValueError):
                api.score([pair],[choices])
        choices.pop('ar-bp')
        with self.assertRaises(ValueError):
            api.score([[-1,1]],[choices])

    def test_pre_policy_exclusion(self):
        jobs = r.registry()[0]
        x = deepcopy(r.source.source.physical()['rows'][0]['branches'][0])
        x['initial'] = check.pin('other reset')
        x['state']['end'] = check.pin('other terminal state')
        x['robot_contacts'] = [0]
        rows = [dict(ticket=r.ticket(j),physical=deepcopy(x),capture=None) for j in jobs]
        ref = dict(key=jobs[0]['reference'],pixels=[86]*5)
        self.assertEqual(r.group(jobs,rows,ref),dict(order=None,reasons=['robot_contacts']))
        rows[1]['physical']['robot_contacts'] = [1]
        with self.assertRaises(ValueError):
            r.group(jobs,rows,ref)
        rows[1]['capture'] = {}
        with self.assertRaises(ValueError):
            r.flags(jobs[1],rows[1])
