from copy import deepcopy
import unittest

import card201 as c
from card201 import p


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pieces = {s:docs for s,docs in c.load().items() if s in (-1,0,2,3)}

    def test_withdrawn_not_failure_partial_not_result(self):
        doc = c.collect(self.pieces)
        self.assertIsNone(doc['full_score'])
        self.assertIsNone(doc['sensitivity'])
        self.assertEqual(doc['quarantine'],[4,22,68])
        self.assertEqual(doc['withheld'],[4,5,22,23,68,69])
        self.assertEqual((doc['new_physical'],doc['views_only'],doc['verified_returns'],len(doc['pending'])),
                         (52,1,62,68))
        for i in doc['withheld']:
            row = doc['ledger'][str(i)]
            self.assertNotIn('after',row)
            self.assertEqual(row['status'],'rejected_device' if i%2==0 else 'not_issued_mate')
        self.assertEqual(len({r['motion'] for r in doc['ledger'].values() if 'motion' in r}),62)

    def test_not_inferred_from_stratification(self):
        rows = c.initial()
        other = [r for i,r in rows.items() if p.anchor(i)['initial']=='other']
        self.assertEqual((len(other),sum(r['strict'] for r in other),sum(r['supported'] for r in other)),(5,1,0))
        self.assertEqual(sum(r['first_strict'] is not None for r in other),4)
        self.assertFalse(rows[0]['strict'])
        self.assertTrue(rows[66]['strict'])

    def test_keep_both_physical_identifiers(self):
        docs,_ = c.unpack(self.pieces)
        view = c.boundary(111,docs[111])
        self.assertEqual(view['status'],'prior_hold')
        self.assertEqual(view['original_ticket'],p.old.controls.p.ticket(21)['key'])
        self.assertNotEqual(view['original_ticket'],p.anchor(111)['hold'])
        self.assertEqual(view['motion'],p.old.existing()[21]['replay'])
        old = c.boundary(24,None)
        self.assertEqual(old['original_ticket'],p.anchor(24)['hold'])
        self.assertEqual(old['status'],'prior_return')
        self.assertRaises(ValueError,c.boundary,24,docs[111])
        self.assertRaises(ValueError,c.boundary,4,docs[4])

    def test_changed_or_missing_shard(self):
        bad = deepcopy(self.pieces)
        bad[3][0]['exclusive_at_end'] = False
        self.assertRaises(ValueError,c.collect,bad)
        self.assertRaises(ValueError,c.collect,{**self.pieces,1:self.pieces[0]})
        bad = deepcopy(self.pieces)
        bad[0].pop()
        self.assertRaises(ValueError,c.collect,bad)
        self.assertRaises(ValueError,c.collect,{**self.pieces,99:[]})

    def test_transition_counts_are_not_net_changes(self):
        def row(a,b):
            return dict(before=dict(strict=a,supported=a,first_strict=123 if a else None),
                        after=dict(strict=b,supported=False))
        data = [row(False,False),row(False,True),row(True,False),row(True,True)]
        v = c.summarize(data)
        self.assertEqual(v['strict'],dict(retained=1,gained=1,lost=1,neither=1,before=2,after=2))
        self.assertEqual(v['supported']['lost'],2)
        self.assertEqual(v['ever_strict_before'],2)
