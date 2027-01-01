"""Tests of exact physical support, silent controls and scoring at question vs request resolution."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lookup474 as a


class Credit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = a.read(a.HERE/'clocks.json')['cases']['8B']
        cls.table = a.book()

    def test_all_expired(self):
        z = a.expand(self.report,self.table)
        for rule,baseline in [('skill',64),('last',32)]:
            x = a.condition(z[rule,'recorded'])['total']
            self.assertEqual((x['active'],x['strict'],x['silent']),(0,baseline,baseline))
            self.assertEqual(x['rescues']+x['harms'],0)
            self.assertEqual(x['success_without_authority'],baseline)
            self.assertIsNone(x['chosen_on_splits']['rate'])

    def test_cannot_interpolate(self):
        report = deepcopy(self.report)
        r = report['rows'][0]
        r['authority_ticks_left'] = self.table[a.identity(r),'skill']['reference']+1
        z = a.condition(a.expand(report,self.table)['skill','recorded'])
        self.assertEqual(z['total']['missing'],1)
        self.assertIsNone(z['total']['strict'])
        self.assertIsNone(z['total']['harms'])
        self.assertEqual(z['full_requests']['missing'],1)
        self.assertIsNone(z['full_requests']['all_pass'])
        self.assertEqual(z['strata']['150']['original']['missing'],1)
        self.assertEqual(z['strata']['150']['reversed']['missing'],0)

    def test_equal_tick_is_required_not_equal_nanoseconds(self):
        report = deepcopy(self.report)
        for r in report['rows']:
            r['authority_ticks_left'] = self.table[a.identity(r),'skill']['reference']
        z = a.expand(report,self.table)
        for rule in a.RULES:
            self.assertEqual(z[rule,'recorded'],z[rule,'quarter_reference'])

    def test_equal_rates_do_not_imply_no_effect(self):
        z = a.condition(a.expand(self.report,self.table)['last','lockstep'])
        totals = z['total']
        self.assertEqual(totals['strict'],totals['silent'])
        self.assertEqual((totals['rescues'],totals['harms']),(32,32))
        self.assertEqual(z['both_wordings']['all_pass'],16)
        self.assertEqual(z['full_requests']['all_pass'],0)

    def test_duplicate_unpaired_or_unsupported(self):
        z = a.expand(self.report,self.table)['skill','recorded']
        with self.assertRaises(ValueError):
            a.paired(z,z[::-1])
        with self.assertRaises(ValueError):
            a.condition(z[:-1]+z[:1])
        z[0]['covered'] = False
        with self.assertRaises(ValueError):
            a.paired(z,z)

    def test_no_inconsistent_silence(self):
        r = self.report['rows'][0]
        item = deepcopy(self.table[a.identity(r),'skill'])
        item['by_remaining'][0] = (False,True)
        with self.assertRaises(ValueError):
            a.lookup(r,item,'recorded')
        with self.assertRaises(ValueError):
            a.lookup(dict(r,hold=1),item,'lockstep')

    def test_release(self):
        clocks = a.read(a.HERE/'clocks.json')
        self.assertEqual(a.pin(clocks),a.TIMING)
        doc = a.read(a.HERE/'credit.json')
        self.assertEqual(a.pin(doc),'5f0128d8e94cb1c3ed641d0dc159329b0877db804c97b9c0fa328dc0539c6957')
        for label,x in clocks['cases'].items():
            self.assertEqual(a.project(x,a.expand(x,self.table)),doc['cases'][label])
        self.assertEqual(doc['paired']['skill']['lockstep']['disagree'],31)
        self.assertEqual(doc['paired']['skill']['quarter_reference']['disagree'],15)
        self.assertEqual(doc['paired']['skill']['recorded']['disagree'],0)
        self.assertIsNone(doc['online_score'])


if __name__=='__main__':
    unittest.main()
