"""Roster and accounting tests. No new actors, observations or action execution."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import motor_transfer339 as cross
from motor_transfer339 import ORDER, pin, earlier, paired


class Crossover(unittest.TestCase):
    def test_complete_before_comparison(self):
        jobs = cross.contract()['jobs']
        self.assertEqual(len(jobs),64)
        self.assertEqual(len({j['key'] for j in jobs}),64)
        pairs = Counter((j['request'],j['arm']) for j in jobs)
        self.assertEqual(len(pairs),32)
        self.assertEqual(set(pairs.values()),{2})
        for i,t in enumerate(ORDER):
            subset = [j for j in jobs if j['request']==t]
            roles = ('ABCD','BCDA','CDAB','DABC')[i%4]
            self.assertEqual([j['id'] for j in subset],
                [t+b+r for b in ('12' if i%2==0 else '21') for r in roles])
            for j in subset:
                self.assertTrue(j['id'].startswith(cross.identity(t,j['bank']==t[0])))
                self.assertEqual(j['registration']['index'],i)
        for n in ('1','2'):
            for f in ('upper','skill'):
                self.assertEqual(len({j['registration'][f] for j in jobs if j['bank']==n}),1)
        for size in (0,8,31,32,63,65):
            d = dict(schema=cross.SCHEMA,starts=cross.START,jobs=pin(jobs),trials=[{}]*size)
            with self.assertRaises(ValueError): cross.verify(d,pin(d))

    def test_reuse_prior_check(self):
        rows, scores = earlier.reference()
        jobs = [dict(j,request=j['id'][:2],bank='original') for j in earlier.clean.tickets()]
        q = cross.group(earlier.clean.TAGS,'original',rows,scores,jobs)
        self.assertEqual(q['endpoints'],paired.example('339')['endpoints'])

    def test_uncertain_is_not_loss(self):
        scores = {}
        for j in cross.tickets():
            taught = j['bank']==j['request'][0]
            key = j['id']
            detected = taught and key[-1]!='B'
            item = scores[key] = dict(strict=detected,supported=detected,tolerant=detected,first_pass=detected,
                correct_first_grasp=taught,strict20=True if detected else None,followed=detected,
                strict_first=220 if detected else None,endpoint_strict_loss=False if detected else None)
            for k in ('returned','actionable_returns','accepted_takeovers','camera_pairs','upper_calls',
                      'skill_calls','sim_ns','wall_ns','wait_inside_wall_ns','camera_inside_packet_ns',
                      'other_run3','other_contact_ticks'):
                item[k]=0
        table = cross.compare_exposure(ORDER,scores)
        self.assertEqual(table['taught']['endpoints']['strict']['paired']['B->D']['gain'],8)
        self.assertEqual(table['taught_to_withheld']['A']['strict']['loss'],8)
        self.assertEqual(table['taught_to_withheld']['A']['strict20']['loss'],0)
        self.assertEqual(table['taught_to_withheld']['D']['strict20']['unpaired'],8)
        self.assertIsNone(table['withheld']['by_arm']['D']['strict20']['fraction'])
        self.assertIsNone(table['withheld']['by_arm']['D']['lost_at_end']['fraction'])
        scores[ORDER[0]+'1B']['strict']=None
        with self.assertRaises(ValueError): cross.compare_exposure(ORDER,scores)

    def test_different_commands_do_not_require_equal_proposals(self):
        a = dict(id='130p1D',start=pin('initial'),choice={'route':'synthetic'},events={},
                 wire=dict(rows=[dict(packet=pin(i),applied=[pin(i)]*10) for i in range(28)]),
                 online=dict(state_trace=[pin(i) for i in range(280)]))
        b = dict(deepcopy(a),id='130p2D')
        self.assertIsNone(cross.cross_fit(a,b)['command']['first'])
        b['wire']['rows'][6]['applied'][1]=pin('other')
        b['wire']['rows'][7]['packet']=pin('later')
        b['online']['state_trace'][61]=pin('moved')
        self.assertEqual(cross.cross_fit(a,b)['command']['first'],61)
        with self.assertRaises(ValueError): cross.cross_fit(b,a)
        b['wire']['rows'][6]['packet']=pin('too early')
        with self.assertRaises(ValueError): cross.cross_fit(a,b)
