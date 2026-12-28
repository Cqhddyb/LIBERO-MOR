from copy import deepcopy
import unittest

import screen201 as screen
from screen201 import p, run


class AlternateAdmission(unittest.TestCase):
    def test_gate_requires_exact_bytes_in_every_workspace(self):
        refs = screen.references()
        self.assertEqual([d['slot'] for d in refs],[0,42,84,122])
        evidence = dict(hardware=screen.HARDWARE,roster=run.PLAN,verified=refs,assets=124,
                        stack=run.prior()['stack'],new_suffixes=0,new_queries=0)
        self.assertEqual(screen.audit(evidence),p.sha(p.encode(evidence)))
        for delta in (dict(hardware='0'*64),dict(new_queries=1),dict(new_suffixes=1),dict(verified=refs[:-1])):
            self.assertRaises(ValueError,screen.audit,dict(evidence,**delta))
        for i in range(4):
            for k in ('rgb','prefix','first_input'):
                bad = deepcopy(evidence)
                bad['verified'][i][k] = refs[(i+1)%4][k]
                self.assertRaises(ValueError,screen.audit,bad)
