import unittest

import exam119 as e
from vla_diag_rua_intent import reversal_profile


class Paired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,cls.identity = e.panel()
        cls.table = cls.spec['tables'][0]['table']

    def test_same_slot(self):
        r = reversal_profile(self.table,dict.fromkeys(('direct','delegate'),dict(release='A',retain='A')))
        self.assertEqual(r,dict(release='direct_first_only',retain='delegate_first_only'))

    def test_same_action(self):
        r = reversal_profile(self.table,dict(direct=dict(release='A',retain='A'),delegate=dict(release='B',retain='B')))
        self.assertEqual(r,dict(release='both_correct',retain='both_wrong'))

    def test_invalid_and_full(self):
        r = reversal_profile(self.table,dict(direct=dict(release='A',retain='B'),delegate=dict(release='INVALID',retain='A')))
        self.assertEqual(r,dict(release='invalid_pair',retain='both_correct'))

    def test_nonexchangeable_models(self):
        self.assertNotEqual(self.identity,e.old.PIN)
        doc = e.json.loads((e.exam.HERE/'decisions.json').read_bytes())
        with self.assertRaises(ValueError):
            e.verify(self.spec,self.identity,doc,24)

    def test_opportunity_not_failure(self):
        from vla_diag_rua_intent import order_card
        t = dict(self.table,delegate=self.table['direct'])
        row = dict(state='first',table=t,responses=None)
        c = order_card([row])
        self.assertEqual(c['eligible']['d'],1)
        self.assertIsNone(c['both_orders']['rate'])
        with self.assertRaises(ValueError):
            order_card([row,row])
        with self.assertRaises(ValueError):
            order_card([dict(row,table=self.table)])

    def test_ledger_and_order(self):
        import card119 as c
        r = c.check()
        self.assertEqual(sum(r['paired'].values()),24)
        doc = e.json.loads((e.HERE/'decisions.json').read_bytes())
        for i in (2,20):
            changed = list(doc['records'])
            changed[i] = changed[i-1]
            with self.assertRaises(ValueError):
                e.verify(self.spec,self.identity,dict(doc,records=changed),24)
