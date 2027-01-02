"""A fresh synthetic choice ledger; never copy a model reply or execute a policy."""
from pathlib import Path
from copy import deepcopy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read483 as reader
from read483 import age, plan, digest, read


def fixture(wait):
    registry = read(plan.PREV/'questions.json')
    actor = digest('artificial transport fixture, no model identity')
    return dict(actor=actor, questions=age.FRESH, answers=[dict(header=r['header'], packet=r['packet'], value=False,
                ns=1, wait_ns=wait) for r in registry['registration']])


class TestSubmission(unittest.TestCase):
    def test_unknown_and_fallback(self):
        doc = fixture(100_000_000)  # two ticks: unmeasured if selected
        out = reader.external(doc, doc['actor'], digest(doc))
        self.assertFalse(out['certified'])
        self.assertIsNone(out['online_score'])
        x, y = [out['model'][w]['observed_wait'] for w in ('at_least', 'less_than')]
        self.assertIsNone(x['strict'])
        self.assertEqual(x['strict_bounds'], [0, 32])
        self.assertEqual(y['would_write'], 0)
        self.assertEqual(y['strict']['hits'], y['strict']['fallback'])

    def test_binding(self):
        doc = fixture(50_000_000)
        for change in ('old', 'actor', 'packet', 'value', 'missing', 'repeat', 'elapsed'):
            bad = deepcopy(doc)
            a = bad['answers']
            if change == 'old':
                bad['questions'] = age.REGISTERED
            if change == 'actor':
                bad['actor'] = age.q.ACTOR
            if change == 'packet':
                a[0]['packet'] = a[1]['packet']
            if change == 'value':
                a[2]['value'] = 0
            if change == 'missing':
                a.pop()
            if change == 'repeat':
                a.append(a[0])
            if change == 'elapsed':
                a[0]['wait_ns'] = 0
            with self.subTest(change=change), self.assertRaises(ValueError):
                reader.external(bad, bad['actor'], digest(bad))
        with self.assertRaises(ValueError):
            reader.external(doc, doc['actor'], '1'*64)


if __name__ == '__main__':
    unittest.main()
