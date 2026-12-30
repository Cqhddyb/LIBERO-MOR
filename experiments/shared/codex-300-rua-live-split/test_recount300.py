"""Second-reader controls use development receipts only."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import recount300 as x


class Independent(unittest.TestCase):
    def setUp(self):
        self.rows,self.model,self.arms = x.inputs('dev')

    def run_read(self):
        return x.recount('dev',self.rows,self.model,self.arms)

    def test_joins_and_pairs(self):
        doc = self.run_read()
        self.model['calls'].reverse()
        other = self.run_read()
        self.assertNotEqual(other.pop('peer'),doc.pop('peer'))
        self.assertEqual(doc,other)
        self.assertEqual(doc['by_state']['wrong_bin']['declined_witnessed'],3)
        self.assertEqual(doc['physical']['ticks'],13440)
        self.assertEqual(doc['paired']['witnessed']['same_instruction_both_starts'],0)

    def test_equal_totals_not_enough(self):
        a,b = self.rows[:2]
        d,e = [q['receipt']['decisions'][0] for q in (a,b)]
        d['packet'],e['packet'] = e['packet'],d['packet']
        a['replay']['images'][0],b['replay']['images'][0] = d['packet'],e['packet']
        with self.assertRaises(ValueError):
            self.run_read()

    def test_reject_bad_logit_and_invalid_hold(self):
        self.model['calls'][0]['logits'] = [float('nan'),0.]
        with self.assertRaises(ValueError):
            self.run_read()
        self.assertEqual(x.reply(dict(logits=[2.,2.],answer='INVALID',local_ns=1,question='q',packet='p'))[-1],
                         'INVALID')

    def test_reject_return_drift(self):
        self.rows[0]['receipt']['returns'][0]['end']['owner'] = 'skill'
        with self.assertRaises(ValueError):
            self.run_read()

    def test_recompute_not_self_report(self):
        self.rows[0]['receipt']['outcome']['witnessed'] = False
        with self.assertRaises(ValueError):
            self.run_read()

    def test_changed_verdict_or_denominator(self):
        doc = self.run_read()
        other = copy.deepcopy(doc)
        other['total']['n'] -= 1
        with self.assertRaises(ValueError):
            x.compare(doc,other)
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.run_read()
