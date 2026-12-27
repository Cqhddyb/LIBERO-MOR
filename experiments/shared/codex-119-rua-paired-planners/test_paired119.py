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
