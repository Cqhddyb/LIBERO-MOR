import copy
from itertools import combinations
import unittest

from bank_audit import bank
import vla_diag_atlas_breadth as metric


def synthetic(totals, limit=5):
    identity=dict(policy='c'*64,adapter='a'*64,reset_seed=5)
    plan=dict(schema=metric.VERSION,layer='synthetic',budget=40,items=[])
    scene=next(iter(bank.SCENES))
    rows=[]
    def span(n):
        return dict(ticks=n,wall_s=.04*n,sim_s=.05*n,blocked_s=.01*n,wall_minus_sim_s=-.01*n)
    for g,r in zip(metric.ATOMS,totals,strict=True):
        for i in range(limit):
            meta=metric.item(scene,i,g,metric.digest(str(i)))
            plan['items'].append(meta)
            hit=i<r
            terminal=dict(horizon=40,strict=hit,relaxed=hit,goal_maintained=hit,strict_first=12 if hit else None,
                          followed=hit,strict20=True if hit else None,other_run3=False,endpoint_strict_loss=False if hit else None)
            process=dict(protocol=metric.PROCESS,terminal=terminal,extra_close=False,regrasp=False,
                         quality=dict(tolerant=hit,first_pass=hit,with_light_contact=False,with_extra_close=False,with_regrasp=False))
            physical=dict(actuation=None,commands_sha256='b'*64,states_sha256='c'*64,end='d'*64,process=process,
                          endpoint=dict(predicates={g:hit},supported={g:hit}))
            result=dict(key=metric.Trial(scene,i,g).key(**identity,budget=40),condition='clean',goal=g,
                        effect=None,physical=physical,replay=metric.digest(physical),
                        online=dict(clock=dict(full=span(40),first_strict=span(12) if hit else None)))
            rows.append(dict(request_id=meta['request_id'],handover=meta['handover'],result=result))
    pin=metric.digest(plan)
    return plan,pin,dict(plan_sha256=pin,identity=identity,rows=rows)


class BreadthTests(unittest.TestCase):
    def test_equal_success_different_tasks(self):
        a,b=[metric.score(*synthetic(values))['scores'] for values in [(5,3,0,0),(2,2,2,2)]]
        for card in (a,b):
            self.assertAlmostEqual(card['episode_rates']['strict']['rate'],.4)
            self.assertAlmostEqual(card['strict_task_macro'],.4)
            self.assertEqual(card['episode_rates']['strict20'],dict(yes=8,n=8,rate=1.))
            self.assertEqual(card['first_strict']['n'],8)
        self.assertEqual((a['every_start']['yes'],b['every_start']['yes']),(1,0))
        self.assertEqual((a['any_start']['yes'],b['any_start']['yes']),(2,4))
        self.assertEqual([c['coverage_complete_five'][-1]['any_strict'] for c in (a,b)],[.5,1.])

    def test_exhaustive_coverage(self):
        for n in range(1,6):
            for r in range(n+1):
                for k in range(1,6):
                    votes=[min(ids)<r for ids in combinations(range(n),k)]
                    if votes:self.assertAlmostEqual(metric.coverage(n,r,k),sum(votes)/len(votes))
                    else:self.assertIsNone(metric.coverage(n,r,k))

    def test_incomplete_vs_no_opportunity(self):
        a,p,d=synthetic((0,0,0,0),limit=2)
        card=metric.score(a,p,d)['scores']
        self.assertIsNone(card['coverage_complete_five'][0]['any_strict'])
        self.assertIsNone(card['episode_rates']['strict20']['rate'])
        self.assertEqual(card['episode_rates']['strict']['rate'],0.)
        self.assertIsNone(card['first_strict']['wall_s'])
        d['rows'].pop()
        self.assertIsNone(metric.score(a,p,d)['scores'])

    def test_overlap_timing_identity_and_receipt(self):
        a,p,d=synthetic((1,2,3,4))
        for kind in ('repeat','state','replay','plan','timing','model','probe','first'):
            plan,data=copy.deepcopy((a,d))
            row=data['rows'][0]['result']
            if kind=='repeat':data['rows'].append(data['rows'][0])
            if kind=='state':data['rows'][0]['handover']='a'*64
            if kind=='replay':row['replay']='bad'
            if kind=='plan':plan['budget']=50
            if kind=='timing':row['online']['clock']['full']['blocked_s']=10
            if kind=='model':data['identity']['adapter']='e'*64
            if kind=='probe':row['condition']='zero'
            if kind=='first':row['online']['clock']['first_strict']=None
            with self.assertRaises(ValueError,msg=kind):metric.score(plan,p,data)
        a['items'][1]['handover']=a['items'][0]['handover']
        with self.assertRaises(ValueError):metric.index(a,metric.digest(a))
