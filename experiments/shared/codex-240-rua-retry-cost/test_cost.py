"""Adversarial toy fork tables, without any model data."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

import independent240 as independent
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_retry_cost as cost


def sample():
    tag = cost.forks.digest
    plan = dict(schema=cost.forks.VERSION,anchors=[],policies={
        k:dict(profile=tag(k),chunk=c) for k,c in [('a',12),('b',10)]})
    rows = []
    choices = {}
    for i,(bits,chosen) in enumerate([('001','switch'),('010','hold'),('100','same'),('000','same'),('111','same')]):
        key = tag(i)
        prefix = {k:tag([k,i]) for k in ('commands','states','end')}
        entry = dict(parent=key,prefix=prefix,source='a',first_input=tag([i,'view']))
        for arm,value in zip(('hold','a','b'),bits,strict=True):
            entry[arm] = tag([i,arm])
            rows.append(dict(key=entry[arm],parent=key,prefix=prefix,arm=arm,motion=tag([i,arm,'motion']),
                window=('3' if value=='1' else '0')*10,contact=False,tick=280,hz=20,horizon=560,
                first_input=entry['first_input'] if arm!='hold' else None,
                skill=tag(arm) if arm!='hold' else None,calls={'hold':0,'a':24,'b':28}[arm]))
        plan['anchors'].append(entry)
        choices[key] = chosen
    return plan,{'candidate':choices},rows


class RetryCost(unittest.TestCase):
    def test_retaining_specific_wins_is_not_matching_the_count(self):
        plan,choices,rows = sample()
        pin = cost.freeze(plan,choices)
        doc = cost.score(plan,choices,pin,rows)
        self.assertEqual(doc,cost.score(plan,choices,pin,rows[::-1]))
        independent.verify(plan,choices,rows,doc)
        r = doc['strict']['menus']['candidate']
        self.assertEqual([r['wins'],r['calls'],r['missed_rescue'],r['no_successful_branch']],[2,100,1,1])
        self.assertEqual(r['oracle_calls_preserve_wins'],28)
        self.assertEqual(r['oracle_calls_match_count'],0)
        self.assertEqual(r['oracle_wins_at_spent_calls'],4)
        self.assertEqual(r['vs_hold']['rescued'],dict(returns=1,retries=1,calls=28))
        self.assertEqual(r['vs_hold']['lost'],dict(returns=1,retries=1,calls=24))
        r['oracle_calls_preserve_wins'] = 0
        self.assertRaises(ValueError,independent.verify,plan,choices,rows,doc)

    def test_exhaustive_outcome_patterns(self):
        bank = {str(i):dict(zip(('hold','a','b'),zip(bits,[0,24,28])))
                for i,bits in enumerate(product((False,True),repeat=3))}
        dynamic = independent.dynamic(bank)
        brute = {}
        for alloc in product(*(r.values() for r in bank.values())):
            successes,calls = map(sum,zip(*alloc))
            brute[successes] = min(calls,brute.get(successes,calls))
        self.assertEqual(dynamic,brute)
        out = {k:{a:dict(strict=value,calls=c) for a,(value,c) in r.items()} for k,r in bank.items()}
        _,points = cost.frontier(out,'strict')
        self.assertEqual(points,[dict(wins=v,calls=brute[v]) for v in range(4,8)])

    def test_invalid_and_missing_are_not_hold(self):
        plan,choices,rows = sample()
        before = cost.freeze(plan,choices)
        key = plan['anchors'][0]['parent']
        choices['candidate'][key] = 'invalid'
        self.assertRaises(ValueError,cost.score,plan,choices,before,rows)
        pin = cost.freeze(plan,choices)
        result = cost.score(plan,choices,pin,rows)
        self.assertIsNone(result['strict']['menus']['candidate'])
        independent.verify(plan,choices,rows,result)
        self.assertRaises(ValueError,cost.score,plan,choices,pin,rows[:-1])
        self.assertRaises(ValueError,cost.score,plan,choices,pin,rows[1:]+rows[1:2])
        del choices['candidate'][key]
        self.assertRaises(ValueError,cost.freeze,plan,choices)

    def test_supported_is_not_a_native_predicate(self):
        plan,choices,rows = sample()
        rows[2]['window'] = '1'*10
        doc = cost.score(plan,choices,cost.freeze(plan,choices),rows)
        self.assertEqual([doc[k]['menus']['candidate']['wins'] for k in ('strict','supported')],[2,1])
        independent.verify(plan,choices,rows,doc)
        other = deepcopy(rows)
        other[2]['calls'] = 24
        self.assertRaises(ValueError,cost.score,plan,choices,cost.freeze(plan,choices),other)

    def test_no_retry_can_help(self):
        plan,choices,rows = sample()
        for r in rows:
            r['contact'] = True
        doc = cost.score(plan,choices,cost.freeze(plan,choices),rows)
        self.assertEqual(doc['strict']['oracle_minimum_calls'],[dict(wins=0,calls=0)])
        self.assertEqual(doc['strict']['menus']['candidate']['no_successful_branch'],5)
        independent.verify(plan,choices,rows,doc)
