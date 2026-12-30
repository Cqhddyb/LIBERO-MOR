from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from plan298 import task as t, digest, bank
from audit298 import PLAN

P = 'a'*64
N = ['main--'+a+'--'+b for a,b in t.combinations(bank.TARGETS[:3],2)]


def fake():
    starts = [dict(scene=n, init=0, trace=digest(n), handover=digest([n]),
                   rgb=dict(agentview=digest([n,1]),robot0_eye_in_hand=digest([n,2])),
                   profiles=dict.fromkeys(bank.ASSIGNMENTS,P)) for n in N]
    return dict(schema=t.core.VERSION, identity=dict(policy='e'*40,adapter='c'*64,reset_seed=7), horizon=10, starts=starts)


def regs(p):
    return [(p,digest(p))]


class Triangle(unittest.TestCase):
    def setUp(self):
        self.plan = fake()
        self.levels = t.freeze([regs(self.plan)],[P])['levels']

    def test_directions_not_votes(self):
        hits = {(n,0,x+'p') for n in N[:2] for x in 'ab'}
        hits.add((N[-1],0,'ap'))
        result = t.stats(self.levels,hits)
        self.assertEqual(result['bidirectional_edges_per_triple'],[1,0,1,0])
        self.assertEqual(result['directions_per_edge'],[3,1,2])
        self.assertEqual(result['anchor_cover']['minimum'],1)
        hits.add((N[-1],0,'bp'))
        result = t.stats(self.levels,hits)
        self.assertEqual(result['bidirectional_edges_per_triple'],[1,0,0,1])
        self.assertEqual(result['anchor_cover'],dict(edges=3,minimum=2,optima=3))
        self.assertEqual(result['fixed_slot'],[2,0,2])
        self.assertEqual(result['changed_slot'],[1,0,1])

    def test_no_triangle_across_layouts(self):
        self.plan['starts'][0]['init'] = 1
        count = t.freeze([regs(self.plan)],[P])['count']
        self.assertEqual(count['triples'],0)
        self.assertEqual(sum(count['swaps'].values()),2)

    def test_unmatched_profile_excludes_whole_start(self):
        self.plan['starts'][0]['profiles']['br'] = None
        p = t.freeze([regs(self.plan)],[P])
        self.assertEqual((p['count']['all']['requests'],p['count']['triples']),(8,0))
        self.assertEqual(p['excluded'][0]['reasons'],['missing'])

    def test_different_camera_or_seed(self):
        for item in ('images','seed'):
            second = deepcopy(self.plan)
            second['identity']['policy'] = 'f'*40
            if item == 'images':
                second['starts'][0]['rgb']['agentview'] = '0'*64
            else:
                second['identity']['reset_seed'] += 1
            self.assertRaises(ValueError,t.freeze,[regs(self.plan),regs(second)],[P,P])

    def test_duplicate_plans(self):
        self.assertRaises(ValueError,t.freeze,[2*regs(self.plan)],[P])
        self.assertRaises(ValueError,t.freeze,[regs(self.plan)]*2,[P]*2)

    def test_bad_pin_and_missing_results(self):
        self.assertRaises(ValueError,t.freeze,[[(self.plan,'2'*64)]],[P])
        seal = digest(t.freeze([regs(self.plan)],[P]))
        data = [[dict(plan_sha256=digest(self.plan),rows=[])]]
        self.assertRaises(ValueError,t.grade,[regs(self.plan)],[P],data,seal)
        self.assertRaises(ValueError,t.grade,[regs(self.plan)],[P],data,'1'*64)

    def test_unbound_answer_set_rejected(self):
        pin = digest(self.plan)
        data = dict(plan_sha256=pin,rows=[dict(proof={},result=dict(key='z'))]*18)
        self.assertRaises(ValueError,t.receipts,regs(self.plan),[data])

    def test_closed_panel(self):
        p = t.parse(HERE/'plan.json')
        doc = t.parse(HERE/'card.json')
        self.assertEqual(digest(p),PLAN)
        self.assertEqual(doc['plan'],PLAN)
        self.assertEqual(doc['count'],t.inventory(p['levels']))
        for row in [*doc['policies'],doc['common']]:
            self.assertIsNone(row['first_object_grasp_correct'])
            for m, result in row['metrics'].items():
                self.assertEqual(sum(result['bidirectional_edges_per_triple']),510)
                self.assertEqual(sum(result['directions_per_edge']),306)
                self.assertEqual(sum(v[m]['passed'] for v in row['by_level']),result['passed'])
                self.assertEqual(result['passed'],sum(k*n for k,n in enumerate(result['directions_per_edge'])))
                for name in ('fixed_slot','changed_slot'):
                    self.assertEqual(sum(result[name]),doc['count']['swaps'][name])


if __name__ == '__main__':
    unittest.main()
