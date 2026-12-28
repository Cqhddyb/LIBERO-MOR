from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import parity223 as panel
from parity223 import api


def row(i,x,y):
    def arm(name,elapsed):
        path = 'direct' if name=='DD' else 'skill'
        command = api.digest(['control',i])
        physical = dict(commands_sha256=command,states_sha256=api.digest(['states',i]),end=api.digest(['end',i]))
        queries = [dict(frame=t,count=1,writer=w,packet=api.digest(['input',i,t]),
                        output=command,sent=command) for t,w in [(0,path),(1,'direct')]]
        n = int(name=='SD')
        wire = dict(path=name,cut=1,ticks=2,chunk=1,queries=queries,acknowledged=2,returned=n,actionable=n,
                    elapsed_ns=elapsed,commands=command,until_cut=api.digest(['prefix',i]))
        return dict(ticket=api.digest([i,name]),admitted=True,condition=api.digest(i),wall_ns=10,
                    physical=physical,replay=api.digest(physical),wire=wire)
    return dict(DD=arm('DD',x),SD=arm('SD',y))


def design(rows):
    return dict(schema=api.VERSION,ticks=2,chunk=1,cut=1,wall_ns=10,deadlines_ns=[4,5,7,8,10],
                pairs=[dict(condition=d['DD']['condition'],DD=d['DD']['ticket'],SD=d['SD']['ticket'],
                            first=api.PATHS[i%2]) for i,d in enumerate(rows)])


class Parity(unittest.TestCase):
    def setUp(self):
        self.rows = [row(1,4,7),row(2,7,4),row(3,4,4)]
        self.plan = design(self.rows)
        self.pin = api.freeze(self.plan)

    def check(self):
        return api.audit(self.plan,self.pin,self.rows)

    def test_same_totals_can_hide_both_directions(self):
        d = self.check()['all']
        self.assertEqual(d['median_sd_minus_dd_ns'],0)
        self.assertEqual(d['median_absolute_gap_ns'],3)
        self.assertEqual(d['max_disagreement'],dict(pairs=2,inclusive_ns=[[5,7]]))
        a = d['observed_by_deadline']
        self.assertEqual(a['4']['neither'],3)
        self.assertEqual(a['5'],dict(both=1,direct_only=1,delegated_only=1,neither=0))
        self.assertEqual(a['5'],a['7'])
        self.assertEqual(a['8']['both'],3)

    def test_sweep_equals_all_integer_deadlines(self):
        for a,b,c,d in product(range(1,7),repeat=4):
            def span(x,y):
                return dict(one_side_ns=None if x==y else [min(x,y)+1,max(x,y)])
            z = api.peak([span(a,b),span(c,d)])
            exact = [int((a<t)!=(b<t))+int((c<t)!=(d<t)) for t in range(1,11)]
            self.assertEqual(max(exact),z['pairs'])
            self.assertEqual([j for lo,hi in z['inclusive_ns'] for j in range(lo,hi+1)],
                             [j for j,n in enumerate(exact,1) if n and n==max(exact)])

    def test_wrong_order_or_missing_arm(self):
        self.rows.reverse()
        self.assertRaises(ValueError,self.check)
        self.rows.reverse()
        self.rows[0].pop('DD')
        self.assertRaises(ValueError,self.check)
        self.rows.pop(0)
        self.assertRaises(ValueError,self.check)

    def test_no_alias_or_moved_deadline(self):
        self.plan['deadlines_ns'].pop(0)
        self.assertRaises(ValueError,self.check)
        self.plan['pairs'].append(self.plan['pairs'][-1])
        self.assertRaises(ValueError,api.freeze,self.plan)
        self.assertRaises(ValueError,api.freeze,dict(design(self.rows),deadlines_ns=[0,10]))
        self.assertRaises(ValueError,api.freeze,dict(design(self.rows),deadlines_ns=[5]))

    def test_malformed_or_not_same_worker_evidence(self):
        for k,v in [('condition','x'),('ticket','x'),('admitted',1),('wall_ns',20)]:
            rows = deepcopy(self.rows)
            rows[0]['SD'][k] = v
            self.assertRaises(ValueError,api.audit,self.plan,self.pin,rows)
        for k,v in [('elapsed_ns',True),('elapsed_ns',10),('elapsed_ns',0),('commands','0'*64),('returned',0),
                    ('actionable',0),('acknowledged',1),('until_cut','d'*64),('chunk',2),('cut',True)]:
            rows = deepcopy(self.rows)
            rows[0]['SD']['wire'][k] = v
            self.assertRaises(ValueError,api.audit,self.plan,self.pin,rows)
        for k in ['packet','output','sent']:
            rows = deepcopy(self.rows)
            rows[0]['SD']['wire']['queries'][0][k] = 'c'*64
            self.assertRaises(ValueError,api.audit,self.plan,self.pin,rows)
        one = self.rows[0]['SD']
        one['physical']['end'] = 'c'*64
        self.assertRaises(ValueError,self.check)
        one['replay'] = api.digest(one['physical'])
        self.assertRaises(ValueError,self.check)

    def test_repeated_field_rejected(self):
        with TemporaryDirectory() as d:
            f = Path(d)/'dup.json'
            f.write_text('{"first":"SD","first":"DD"}')
            self.assertRaises(ValueError,api.load,f)

    def test_registered_assignment_only(self):
        plan,pin = panel.locked()
        self.assertEqual(pin,'0907e5c35d214b37d1490aec1dceae162df7396775e2b5782ded007220fe56bf')
        self.assertEqual(len(plan['groups']),30)
        self.assertEqual(set(range(32))-set(plan['groups']),{4,16})
        self.assertNotEqual(plan['full']['140'],plan['full']['145'])
