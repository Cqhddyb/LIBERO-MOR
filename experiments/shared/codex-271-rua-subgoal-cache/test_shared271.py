"""Keep both counterexamples visible, including the one that passes native strict."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import shared271 as shared


class Shared(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs,cls.rows,_,_ = shared.parent.inputs(True)

    def test_complete_panel(self):
        doc = shared.check()
        self.assertEqual(shared.digest(doc),'392c3b912dcaa1bc4ffcbfb04ca22496650009edd931b04f7ba25c83734a116d')
        self.assertIsNone(doc['pooled'])
        self.assertIsNone(doc['strict_score'])
        self.assertEqual(doc['first_panels'],shared.audit.FIRST)
        result = doc['shared']['result']
        for key in ('n','opportunities','synchronized','uninterrupted','lost','recovered','late_first'):
            self.assertEqual(result[key],sum(v[key] for v in doc['by_destination'].values()))
        self.assertEqual(result['uninterrupted']+result['recovered'],347)
        self.assertEqual(result['invalidated_without_finger'],20)

    def test_latched_but_not_complete(self):
        differences = []
        for i,(j,r) in enumerate(zip(self.jobs,self.rows,strict=True)):
            first,second = shared.main.to_columns(j,r)
            verdict = shared.api.trace(first,second)
            if verdict['synchronized']!=verdict['latch_any_window']:
                self.assertTrue(verdict['first_end'] and not verdict['second_end'])
                strict = shared.parent.count(i,j,r)['strict']
                differences.append((i,j['goal'],second[-10:],strict))
        self.assertEqual(differences,[(85,'ar-br','2222222222',False),(169,'ar-br','3313333333',True)])

    def test_refuse_truncation_and_mispaired_endpoints(self):
        for rows in (self.rows[:-1],self.rows[::-1]):
            with self.assertRaises(ValueError):
                shared.grouped(self.jobs,rows)
