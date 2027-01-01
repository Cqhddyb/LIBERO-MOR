"""Tamper checks on the public report, no producer or simulator."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import receipt455 as r


class Public(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = r.design()
        cls.data = r.read(r.HERE/'oft.json')

    def test_seal(self):
        self.assertEqual(r.audit(self.data,self.spec),r.SEAL)

    def test_falsified_roles(self):
        for name in ('direct','delegate','alternate'):
            for key in ('next_direct','terminal_returns','delegated_again','returns','can_act_after_return'):
                altered = deepcopy(self.data)
                altered['replay']['routes'][name][key] += 1
                self.assertRaises(ValueError,r.audit,altered,self.spec)

    def test_routes_agree_but_not_native(self):
        altered = deepcopy(self.data)
        for row in altered['replay']['routes'].values():
            row.update(applied='f'*64,proposed='f'*64)
        self.assertRaises(ValueError,r.audit,altered,self.spec)
        altered['native_sha256'] = 'f'*64
        self.assertNotEqual(r.audit(altered,self.spec),r.SEAL)

    def test_wrong_denominator_and_claims(self):
        for k,v in [('success',1),('pace',0),('new_inferences',105),('physical_trials',3),('demo',True)]:
            altered = deepcopy(self.data)
            altered['replay'][k] = v
            self.assertRaises(ValueError,r.audit,altered,self.spec)
        for k,v in [('native_calls',105),('autonomous_decisions',35),('resets',3),('synthetic_sensors',1)]:
            self.assertRaises(ValueError,r.audit,{**self.data,k:v},self.spec)

    def test_wrong_capture_and_grip(self):
        altered = deepcopy(self.data)
        altered['replay']['routes']['delegate']['camera'].update(hits=0,captures=140)
        self.assertRaises(ValueError,r.audit,altered,self.spec)
        altered = deepcopy(self.data)
        altered['replay']['routes']['alternate']['continuous_grip_ticks'] = 280
        self.assertRaises(ValueError,r.audit,altered,self.spec)


if __name__=='__main__':
    unittest.main()
