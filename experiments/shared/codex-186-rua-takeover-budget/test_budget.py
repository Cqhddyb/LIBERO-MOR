from fractions import Fraction
from itertools import product
import json
import unittest

from card186 import budget as b


def sample():
    def c(direct,delegate,take):
        def r(code):
            return {m:bool(code & (1<<i)) for i,m in enumerate(b.METRICS)}
        return dict(direct=r(direct),delegate=r(delegate),selected='direct' if take else 'delegate',
                    observed=r(direct if take else delegate))
    rows = [dict(key='a',eligible=True,normal=c(0,3,0),interrupted=c(7,1,1)),
            dict(key='b',eligible=True,normal=c(7,2,1),interrupted=c(0,5,0)),
            dict(key='c',eligible=False,normal=c(4,1,1),interrupted=c(1,3,1)),
            dict(key='d',eligible=False,normal=c(0,7,0),interrupted=c(6,5,0))]
    return dict(registered=list('abcd'),pairs=rows)


class Budget(unittest.TestCase):
    def test_against_all_allocations(self):
        doc = sample()
        report = b.evaluate(doc)
        for field,rows in [('scheduled',doc['pairs']),('opportunities',doc['pairs'][:2])]:
            count = report[field]
            cases = [p[s] for p in rows for s in b.SIDES]
            n = len(cases)
            obs = tuple(int(x['selected']=='direct') for x in cases)
            quota = [a+c for a,c in zip(obs[::2],obs[1::2])]
            self.assertEqual((sum(obs)*20,n*40),(count['direct_ticks'],count['final_ticks']))
            def stats(vals):
                q = Fraction(sum(vals),len(vals))
                return dict(minimum=min(vals),maximum=max(vals),uniform={'numerator':q.numerator,'denominator':q.denominator})
            for m,events in count['events'].items():
                def score(alloc):
                    return sum(r[('delegate','direct')[i]][m] for r,i in zip(cases,alloc,strict=True))
                possible = {x:score(x) for x in product((0,1),repeat=n)}
                self.assertEqual(events['observed'],possible[obs])
                for k in range(n+1):
                    exact = stats([v for x,v in possible.items() if sum(x)==k])
                    self.assertEqual(events['curve'][k],dict(exact,k=k,direct_ticks=k*20))
                self.assertEqual(events['fixed_total'],events['curve'][sum(obs)])
                by_pair = events['fixed_by_pair']
                exact = stats([v for x,v in possible.items() if [sum(x[j:j+2]) for j in range(0,n,2)]==quota])
                self.assertEqual(exact,{k:by_pair[k] for k in exact})
                self.assertEqual(by_pair['swap_all'],score([obs[i^1] for i in range(n)]))

    def test_no_opportunities_or_no_choice(self):
        doc = sample()
        for row in doc['pairs']:
            row['eligible'] = False
        self.assertIsNone(b.evaluate(doc)['opportunities']['events'])
        for key in ('direct','delegate'):
            for p in doc['pairs']:
                for side in b.SIDES:
                    r = p[side]
                    r.update(selected=key,observed=r[key])
            a = b.evaluate(doc)['scheduled']
            self.assertEqual(a['pairs_by_uses'][1],0)
            self.assertTrue(all(v['fixed_by_pair']['minimum']==v['fixed_by_pair']['maximum']==v['observed']
                                for v in a['events'].values()))

    def test_not_a_free_hold(self):
        for key in ('invalid','unknown',None):
            doc = sample()
            doc['pairs'][2]['normal']['selected'] = key
            with self.assertRaises(ValueError):
                b.evaluate(doc)

    def test_incomplete_or_inconsistent_evidence(self):
        for change in (lambda d:d['pairs'].pop(),lambda d:d['registered'].append('a'),
                       lambda d:d['pairs'][0]['normal'].pop('direct'),
                       lambda d:d['pairs'][0]['normal']['observed'].update(strict=False),
                       lambda d:d['pairs'][0]['interrupted']['delegate'].update(tolerant=0)):
            doc = sample()
            change(doc)
            with self.assertRaises(ValueError):
                b.evaluate(doc)
        with self.assertRaises(ValueError):
            json.loads('{"pairs":[],"pairs":[]}',object_pairs_hook=b.unique)

    def test_unordered_receipts(self):
        doc = sample()
        expected = b.evaluate(doc)
        doc['pairs'].reverse()
        self.assertEqual(b.evaluate(doc),expected)
