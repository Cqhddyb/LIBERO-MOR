"""Rejection must survive a new seal, not only a checksum comparison."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prefix_rejection339 as audit
from prefix_rejection339 import m, pin

SEAL = '4264d7ea43479bc1755c46139ff6abf42f6de9d826f2f53c5c8b385cca3eb221'


class Rejection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit.load(m.HERE)

    def test_ineligible(self):
        card = audit.verify(self.data,SEAL)
        self.assertEqual(m.encode(card),m.encode(m.read(m.HERE/'rejected-card.json')))
        self.assertFalse(card['eligible'])
        for k in ('participant_score','which_sensor','exposure_effect'):
            self.assertIsNone(card[k])
        within = card['audit']['permissions']
        self.assertEqual(within['pairs'],96)
        self.assertEqual(card['audit']['across_banks']['pairs'],32)
        self.assertGreater(within['rejected_pairs'],0)
        self.assertEqual(set(within['field_counts']),{'packet'})
        self.assertGreater(within['pair_queries_with_differences'],within['distinct_conflicting_contexts'])

    def test_resealed_tampering(self):
        for fault in ('truncated','reordered','role','supplement','state','score','start','raw'):
            records = self.data['records'].copy()
            r = records[0] = deepcopy(records[0])
            if fault=='truncated': records.pop()
            if fault=='reordered': records[0],records[32] = records[32],records[0]
            if fault=='role': r['wire']['arm'] = 'fixed'
            if fault=='supplement': records[13] = dict(records[13],replay=pin('new'))
            if fault=='state': r['states'][0] = pin('other')
            if fault=='score': r['wire']['score'] = 0
            if fault=='start': r['wire']['rows'][0]['packet'] = pin('bad')
            if fault=='raw': r['camera'] = 'not allowed'
            wrong = dict(self.data,records=records)
            with self.subTest(fault=fault),self.assertRaises(ValueError): audit.verify(wrong,pin(wrong))

    def test_divergence_includes_same_tick_not_future(self):
        a = self.data['records'][0]
        b = deepcopy(a)
        calls = b['wire']['rows']
        calls[10]['applied'][0] = pin('first difference')
        calls[10]['packet'] = pin('at decision')
        calls[11]['packet'] = pin('different history')
        count,diff = audit.contrast(a,b,True)
        self.assertEqual(count,11)
        self.assertEqual(diff,[dict(at=100,fields=['packet'])])
        calls[8]['delegate'] = not calls[8]['delegate']
        self.assertEqual(audit.contrast(a,b,False)[1],diff)
        self.assertEqual(audit.contrast(a,b,True)[1][0],dict(at=80,fields=['delegate']))

    def test_independent_grouping_by_command_bytes(self):
        from collections import defaultdict
        from itertools import combinations
        card = m.read(m.HERE/'rejected-card.json')
        for name,slot in [('permissions',5),('across_banks',4)]:
            groups = defaultdict(list)
            for record in self.data['records']:
                tag = record['id']
                key = tag[:slot]+tag[slot+1:]
                tape = []
                for q in record['wire']['rows']:
                    groups[key,tuple(tape)].append((tag,q))
                    tape.extend(q['applied'])
            queried,bad = 0,0
            issues = defaultdict(list)
            for batch in groups.values():
                bad += int(len({item['packet'] for _,item in batch})>1)
                for (t,x),(u,y) in combinations(batch,2):
                    queried+=1
                    if x['packet']!=y['packet']:
                        issues[t,u].append(x['tick'])
            original = card['audit'][name]
            self.assertEqual(queried,original['paired_queries'])
            self.assertEqual(bad,original['distinct_conflicting_contexts'])
            self.assertEqual(dict(issues),{(q['left'],q['right']):[d['at'] for d in q['disagreements']]
                             for q in original['issues']})
