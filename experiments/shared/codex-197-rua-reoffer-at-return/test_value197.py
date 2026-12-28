from copy import deepcopy
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_retry_value as v


class RetryValue(unittest.TestCase):
    def setUp(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'new'
            v.demo(folder)
            self.plan,self.rows,self.choices = [v.read(folder/(f+'.json')) for f in ('plan','branches','choices')]
        self.pin = v.register(self.plan)[0]
        self.out = v.results(self.plan,self.pin,self.rows[::-1])

    def test_costly_retry_and_opportunity(self):
        x = v.score(self.out,self.choices)['strict']
        self.assertEqual([x[k] for k in ('both','only_hold','only_retry','neither')],[1]*4)
        self.assertEqual((x['oracle'],x['always_hold'],x['always_retry']),(3,2,2))
        d = x['projection']
        self.assertEqual((d['gains'],d['costs'],d['successes'],d['skill_calls']),(1,1,2,56))
        self.assertEqual(v.score(self.out)['supported']['oracle'],3)

    def test_same_number_exact(self):
        for n in range(5):
            successes = []
            for attempt in combinations(self.out,n):
                choices = {i:'retry' if i in attempt else 'hold' for i in self.out}
                d = v.score(self.out,choices)['strict']['projection']
                successes.append(sum(self.out[i][choice]['strict'] for i,choice in choices.items()))
                self.assertEqual(d['successes'],successes[-1])
            q = d['same_count_uniform']
            self.assertEqual(q['numerator']*len(successes),q['denominator']*sum(successes))
            self.assertEqual((min(successes),max(successes)),(d['same_count_min'],d['same_count_max']))

    def test_strict_is_not_support(self):
        self.rows[0].update(window='1'*10)
        self.rows[3].update(contact=True)
        summary = v.score(v.results(self.plan,self.pin,self.rows))
        self.assertEqual((summary['strict']['always_hold'],summary['supported']['always_hold']),(2,1))
        self.assertEqual(summary['strict']['always_retry'],1)

    def test_invalid_decision_and_ambiguous_identity(self):
        k = next(iter(self.choices))
        self.choices[k] = 'INVALID'
        self.assertRaises(ValueError,v.score,self.out,self.choices)
        del self.choices[k]
        self.assertRaises(ValueError,v.score,self.out,self.choices)
        self.assertRaises(ValueError,v.results,self.plan,self.pin,self.rows[1:])
        self.assertRaises(ValueError,v.results,self.plan,'0'*64,self.rows)
        self.assertRaises(ValueError,v.unique,[('duplicate',1),('duplicate',2)])
        for d in (dict(side='retry'),dict(motion=self.rows[1]['motion']),dict(key=self.rows[1]['key']),
                  dict(tick=270),dict(hz=10),dict(calls=1),dict(horizon=559),dict(contact=0),dict(window='4'*10),
                  dict(skill=self.plan['skill']),dict(prefix=self.rows[2]['prefix'])):
            rows = deepcopy(self.rows)
            rows[0].update(d)
            with self.subTest(bad=d),self.assertRaises(ValueError):
                v.results(self.plan,self.pin,rows)
