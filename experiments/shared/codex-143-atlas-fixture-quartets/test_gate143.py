from copy import deepcopy
from itertools import product
from types import SimpleNamespace
import unittest

import numpy as np

import gate143 as g


def controls(i=0):
    s,pair = g.panels()[i]
    q = [-.15 if x==s.opened else .002 for x in g.art.LEVELS]+[.8 if s.knob_on else -.002]
    common = dict(trace='0'*64,end='1'*64,fixtures='2'*64,joints=list(range(4)),q0=q,q30=q,
                  predicate_agreement=True,initial_true=True,goal_hit=False,range=[0.]*4,mm=0.,degrees=0.)
    data = [dict(state=dict(request_id=s.compile(act)[0]['request_id'],**common)) for act in g.requests(pair)]
    cpu = dict(index=i,handover=data,passive=dict(trace='3'*64,truth='0'*g.BUDGET))
    view = dict(rgb=dict(zip(g.cam.VIEWS,['4'*64,'5'*64])),samples=0,pixels=[1]*4)
    return cpu,[dict(view=deepcopy(view),**deepcopy(row)) for row in data]


class FixtureQuartet(unittest.TestCase):
    def test_full_publication_and_direction_bias(self):
        r = g.verify(g.HERE/'admission.json')
        self.assertEqual(g.sha(g.encode(r)),'33d75c3a0b8f196987dbc6e6364b350b5970900117e421683a1d7c0368dc0c2a')
        self.assertEqual(r['groups'],[1,2,6,9,10])
        self.assertEqual((r['eligible_requests'],r['policy_calls']),(20,0))
        for i,row in enumerate(r['rows']):
            self.assertEqual(g.cpu_failures(i,row['cpu']),[])
            self.assertEqual(len(row['gpu']),4)
            self.assertEqual(row['cpu']['passive']['truth'],'0'*g.BUDGET)
            self.assertGreater(row['gpu'][0]['view']['pixels'][3],0)
            if i in r['groups']:
                self.assertTrue(g.panels()[i][1][0].startswith('close_'))
            else:
                self.assertEqual(r['rejected'][str(i)],['invisible_'+g.panels()[i][1][0]])

    def test_schedule(self):
        plan = g.locked()
        self.assertEqual(g.sha(g.encode(plan)),'6f2e12551aac7e5638628bf4aaf99fccd3661c0f320a816f8c48ca20ca460997')
        panels = g.panels()
        self.assertEqual([s.scene.id for s,_ in panels],list(g.art.SCENES))
        self.assertEqual({pair for _,pair in panels},
            {(op+'_'+level,k) for op,level,k in product(('open','close'),g.art.LEVELS,('on','off'))})
        self.assertRaises(ValueError,g.match,set())
        for s,pair in panels:
            a,b,ab,ba = g.requests(pair)
            self.assertEqual(a+b,ab)
            self.assertEqual(b+a,ba)
            self.assertEqual(s.compile(ab)[0]['predicates'],s.compile(ba)[0]['predicates'])
            self.assertNotEqual(s.compile(ab)[0]['instruction'],s.compile(ba)[0]['instruction'])

    def test_gate_and_missing_arm(self):
        rows = [dict(zip(('cpu','gpu'),controls(i))) for i in range(12)]
        self.assertEqual(g.report(rows)['eligible_requests'],48)
        self.assertRaises(ValueError,g.report,rows[1:])
        rows[0]['cpu']['handover'][0]['state']['trace'] = '9'*64
        self.assertRaises(ValueError,g.report,rows)
        rows[0]['gpu'] = None
        self.assertEqual(g.report(rows)['rejected'],{'0':['different_reset']})
        self.assertEqual(g.report(rows)['eligible_requests'],44)

    def test_stability_and_passive_motion(self):
        cpu,gpu = controls()
        for prefix,expected in [('33033',[]),('13123',['passive_drawer']),('232',['passive_knob']),
                                ('333',['passive_drawer','passive_knob'])]:
            cpu['passive']['truth'] = prefix.ljust(g.BUDGET,'0')
            self.assertEqual(g.cpu_failures(0,cpu),expected)
        cpu['passive']['truth'] = '0'*(g.BUDGET-1)
        self.assertRaises(ValueError,g.cpu_failures,0,cpu)
        cpu,gpu = controls()
        cpu['handover'][2]['state']['q30'] = [0.,.002,.002,-.002]
        self.assertIn('q30',g.cpu_failures(0,cpu))

    def test_visible_targets_not_whole_scene(self):
        for i,(s,pair) in enumerate(g.panels()):
            cpu,gpu = controls(i)
            for r in gpu:
                r['view']['pixels'] = [int(k in map(g.art.axis,pair)) for k in range(4)]
            self.assertEqual(g.reasons(i,cpu,gpu),[])
            gpu[3]['view']['pixels'][3] = 0
            self.assertEqual(g.reasons(i,cpu,gpu),['image_mismatch','invisible_'+pair[1]])
            gpu[0]['state']['fixtures'] = '9'*64
            self.assertIn('cpu_mismatch',g.reasons(i,cpu,gpu))
            gpu[2]['view']['rgb'][g.cam.VIEWS[0]] = 'bad'
            self.assertRaises(ValueError,g.reasons,i,cpu,gpu)

    def test_count_descendants_not_fixed_bases(self):
        model = SimpleNamespace(nbody=9,body_parentid=[0,0,1,2,1,1,0,6,7],
                                jnt_bodyid=[2,4,5,7],jnt_qposadr=np.array([11,8,10,16]))
        ids = np.array([0,1,2,3,3,4,5,6,7,8])
        self.assertEqual(g.visible(model,ids,[11,8,10,16]),[3,1,1,2])
        self.assertRaises(ValueError,g.visible,model,ids,[11,8,11,16])


if __name__=='__main__':
    unittest.main()
