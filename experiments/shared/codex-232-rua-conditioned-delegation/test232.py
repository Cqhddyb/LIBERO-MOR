from collections import Counter
from copy import deepcopy
from itertools import permutations, product
import unittest

import exam232 as e
import vla_diag_rua_conditioned as c


def sample():
    rows = {}
    for i, bits in enumerate(('100','011','000','010','111','001','010','110')):
        r = dict(source='a' if i < 4 else 'b')
        for a, b, calls in zip(c.ARMS, bits, (0, 24, 28), strict=True):
            r[a] = dict(strict=b=='1', supported=b=='1' and i%2 == 0, calls=calls)
        rows[i] = r
    return rows


class Routing(unittest.TestCase):
    def test_complete_histogram(self):
        rows = sample()
        choices = dict(enumerate(['hold','switch','switch','same','switch','same','hold','hold']))
        result = c.evaluate(rows, choices)
        self.assertEqual(result['by_source']['b']['strict']['allocation'], dict(hold=2, a=1, b=1))
        for m in c.panel.METRICS:
            hist = Counter()
            for a, b in product(set(permutations('hbba')), set(permutations('abhh'))):
                hist[sum(rows[i]['hold' if k == 'h' else k][m] for i,k in enumerate(a+b))] += 1
            s = result['overall'][m]
            self.assertEqual(s['assignments'], 144)
            self.assertEqual(s['histogram'], {str(k):v for k,v in hist.items()})
            self.assertEqual(s['skill_calls'], 2*24 + 3*28)

    def test_no_within_group_choice(self):
        rows = sample()
        for word in c.panel.RELATIVE:
            result = c.evaluate(rows, dict.fromkeys(rows, word))['overall']['strict']
            self.assertEqual((result['shortfall'], result['assignments']), (0,1))
            self.assertEqual(result['above_uniform']['numerator'], 0)

    def test_partial_or_extra(self):
        rows = sample()
        for choices in ({}, None, dict.fromkeys(rows, 'invalid'), dict.fromkeys(range(9), 'same')):
            with self.assertRaises(ValueError):
                c.evaluate(rows, choices)
        with self.assertRaises(ValueError):
            c.evaluate({0:rows[0]}, {0:'hold'})

    def test_budget_or_verdict_drift(self):
        for field, value in [('calls', 25), ('strict', 1)]:
            rows = sample()
            rows[3]['a'][field] = value
            with self.assertRaises(ValueError):
                c.evaluate(rows, dict.fromkeys(rows, 'switch'))

    def test_group_conditioning_changes_bounds(self):
        rows = sample()
        for r in rows.values():
            for arm in ('a','b'):
                r[arm]['strict'] = r['source'] != arm
        result = c.evaluate(rows, dict.fromkeys(rows, 'same'))['overall']['strict']
        self.assertEqual((result['maximum'], result['unconstrained_maximum']), (0,8))

    def test_packet_identity(self):
        spec, _ = e.frozen()
        self.assertEqual(spec['worker']['model'], e.endpoint.worker.REV)
        self.assertEqual(e.endpoint.unpack(e.endpoint.worker.synthetic())[0], 0)
        self.assertEqual(set(spec['pilot']).intersection(spec['rest']), set())
        self.assertEqual(spec['packets'], 'a882f54a5a42eb4643ffc83599dd09a4a7d39c96eff813bf6e57e7bcd3b64c06')

    def test_reject_unrelated_worker(self):
        body = deepcopy(e.read(e.exam.HERE / 'first_answers.json'))
        body['roster'] = e.sha(e.encode(e.frozen()[0]))
        with self.assertRaisesRegex(ValueError, 'unexpected worker'):
            e.verify('pilot', body)
