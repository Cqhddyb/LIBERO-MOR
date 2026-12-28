"""An exhaustive randomization check on synthetic branch evidence only."""
from copy import deepcopy
from fractions import Fraction
from itertools import permutations,product
from pathlib import Path
from random import Random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_local_allocation as api


def toy(n=3):
    digest = api.forks.digest
    plan = dict(schema=api.forks.VERSION,anchors=[],policies={
        a:dict(profile=digest(a),chunk=size) for a,size in [('a',12),('b',10)]})
    starts,words,policy,branches = [],{},{},[]
    for i in range(n):
        start = dict(start=digest(['start',i]),request=digest(['request',i]))
        starts.append(start)
        for source in ('a','b'):
            key = start[source] = digest([i,source])
            words[key] = 'put the bowl on the plate'
            policy[key] = 'switch'
            item = dict(parent=key,prefix={k:digest([key,k]) for k in ('commands','states','end')},
                        first_input=digest(['photo',key]),source=source)
            for arm in ('hold','a','b'):
                item[arm] = digest([key,arm])
                branches.append(dict(key=item[arm],arm=arm,parent=key,motion=digest([key,arm,'motion']),
                         skill=digest(arm) if arm!='hold' else None,tick=280,hz=20,horizon=560,prefix=item['prefix'],
                         first_input=item['first_input'] if arm!='hold' else None,calls={'a':24,'b':28,'hold':0}[arm],
                         contact=False,window=('3' if arm not in ('hold',source) else '0')*10))
            plan['anchors'].append(item)
    return plan,starts,words,{'test':policy},branches


def run(data):
    *docs,rows = data
    return api.report(*docs,pin=api.freeze(*docs),rows=rows)['menus']['test']


class Allocation(unittest.TestCase):
    def test_constant_switch_is_not_feedback(self):
        d = toy()
        record = run(d)
        self.assertEqual(record['calls'],156)
        fixed = record['controls']['source_instruction']
        self.assertEqual(fixed['variable_groups'],0)
        self.assertIsNone(fixed['effects']['strict']['all']['successes']['excess'])
        self.assertIsNone(fixed['effects']['strict']['variable'])
        changed = record['controls']['within_start']
        self.assertEqual(changed['variable_returns'],6)
        self.assertEqual(changed['effects']['strict']['all']['successes'],dict(observed=6,uniform=[3,1],excess=[3,1]))

    def test_concrete_arm_can_be_constant_after_different_words(self):
        d = toy()
        for start in d[1]:
            d[3]['test'][start['a']] = 'same'
        case = run(d)
        self.assertEqual(case['allocation'],dict(a=6,b=0,hold=0))
        self.assertEqual(case['controls']['within_start']['variable_groups'],0)

    def test_exact_instruction_not_normalized(self):
        d = toy(2)
        for k in ('a','b'):
            endpoint = d[1][0][k]
            d[2][endpoint] += '.'
            d[3]['test'][endpoint] = 'hold'
        pools = run(d)['controls']['source_instruction']
        self.assertEqual((pools['groups'],pools['singletons'],pools['variable_returns']),(4,4,0))

    def test_opposite_results_identical_usage(self):
        d = toy(2)
        left,right = [u['a'] for u in d[1]]
        for z in d[-1]:
            if z['parent']==left and z['arm']=='b':z['window']='0'*10
        policy=d[3]['test']
        policy[left]='hold'
        a = run(d)
        policy[left],policy[right] = policy[right],policy[left]
        b = run(d)
        self.assertEqual((a['calls'],a['allocation']),(b['calls'],b['allocation']))
        excess = lambda x:x['controls']['source_instruction']['effects']['strict']['all']['rescued']['excess']
        self.assertEqual((excess(a),excess(b)),([1,2],[-1,2]))

    def test_invalid_does_not_mean_hold(self):
        d = toy()
        d[3]['test'][d[1][0]['a']]='invalid'
        out = run(d)
        self.assertIsNone(out['controls'])
        self.assertIsNone(out['calls'])
        self.assertEqual(out['invalid'],1)

    def test_incomplete_or_changed(self):
        *docs,branches = toy()
        tag = api.freeze(*docs)
        self.assertRaises(ValueError,api.report,*docs,rows=branches)
        for bad in (branches[:-1],branches[1:]+[branches[1]]):
            self.assertRaises(ValueError,api.report,*docs,pin=tag,rows=bad)
        changed = deepcopy(docs)
        changed[2][changed[1][0]['a']] += 'x'
        self.assertRaises(ValueError,api.freeze,*changed)
        changed[2][changed[1][0]['b']] += 'x'
        self.assertRaises(ValueError,api.report,*changed,pin=tag,rows=branches)
        changed = deepcopy(docs)
        changed[1][0]['b'] = changed[1][1]['b']
        self.assertRaises(ValueError,api.freeze,*changed)
        changed = deepcopy(docs)
        changed[-1]['test'].popitem()
        self.assertRaises(ValueError,api.freeze,*changed)
        self.assertIsNone(api.report(*docs)['branches'])

    def test_exhaustive_assignments_and_recipient_outcomes(self):
        rng = Random(246)
        for _ in range(24):
            d = toy()
            for row in d[-1]:
                row['window'] = rng.choice(['3','1','0'])*10
                row['contact'] = rng.random()<.2
            for k in d[3]['test']:
                d[3]['test'][k] = rng.choice(['hold','same','switch'])
            record = run(d)
            real = {}
            pairs = []
            for unit in d[1]:
                pairs.append([unit['a'],unit['b']])
                for src,dest in [('a','b'),('b','a')]:
                    k = unit[src]
                    real[k] = {'hold':'hold','same':src,'switch':dest}[d[3]['test'][k]]
            for mode,cells in [('within_start',pairs),('source_instruction',list(zip(*pairs)))]:
                runs = [list(permutations([real[k] for k in cell])) for cell in cells]
                for metric in ('strict','supported'):
                    old = record['controls'][mode]['effects'][metric]['all']
                    wins = {(r['parent'],r['arm']):not r['contact'] and r['window'][0] in
                            ('13' if metric=='strict' else '3') for r in d[-1]}
                    outcomes=[]
                    for assignment in product(*runs):
                        pairs2 = [(k,a) for cell,order in zip(cells,assignment) for k,a in zip(cell,order)]
                        self.assertEqual(sum({'hold':0,'a':24,'b':28}[a] for _,a in pairs2),record['calls'])
                        outcomes.append([sum(wins[k,a] for k,a in pairs2),
                                         sum(not wins[k,'hold'] and wins[k,a] for k,a in pairs2),
                                         sum(wins[k,'hold'] and not wins[k,a] for k,a in pairs2)])
                    for i,col in enumerate(('successes','rescued','lost')):
                        self.assertEqual(old[col]['observed'],outcomes[0][i])
                        self.assertEqual(Fraction(*old[col]['uniform']),Fraction(sum(x[i] for x in outcomes),len(outcomes)))


if __name__=='__main__':
    unittest.main()
