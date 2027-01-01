"""Protocol regressions over closed examples and deliberately corrupted copies."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_matched_delivery as check
from vla_diag_rua_matched_delivery import digest


class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = check.archive('439')
        cls.b = check.archive('441')
        cls.cat = check.lift.catalog()

    def setUp(self):
        m=patch.object(check.lift,'catalog',return_value=self.cat)
        m.start()
        self.addCleanup(m.stop)

    def test_controls(self):
        report = check.example()
        self.assertEqual(digest(report),'3025b65eaa58f094e2a6ac3fa15bd7b4365399e402b41ad21307daa14bbc16f0')
        a,b,c=[v['summary'] for v in report.values()]
        self.assertEqual((a['authority_differs'],a['same_except_authority_and_time']),(4,4))
        self.assertEqual((b['first_change_on_switch'],b['first_change_on_loaded_switch']),(4,0))
        self.assertEqual((c['first_change_on_switch'],c['first_change_on_loaded_switch']),(4,4))
        self.assertEqual(c['first_change_channel'],{'grip':4})
        self.assertEqual(c['outcomes']['strict']['left_only'],4)

    def test_duplicate_mismatch_mixed(self):
        left=self.a['direct']
        for candidate in [left,self.b['keep']]:
            with self.assertRaises(ValueError):check.compare(left,candidate)
        p,pin,ev,seal=deepcopy(self.a['hybrid'])
        p['protocol']=check.carry.VERSION
        with self.assertRaises(ValueError):check.compare(left,(p,digest(p),ev,seal))

    def test_incomplete_and_misordered(self):
        for fault in ('end','replay','scope','order','grip'):
            p,pin,ev,_=deepcopy(self.a['hybrid'])
            units=ev['units']
            if fault=='end':units.pop()
            if fault=='replay':units[0]['trace']['replayed']=digest('void')
            if fault=='scope':units[0]['trace']['blocks'].pop()
            if fault=='grip':units[0]['blocks'][3]['grip']=digest('new')
            if fault=='order':units.reverse()
            with self.assertRaises(ValueError,msg=fault):
                check.compare(self.a['direct'],(p,pin,ev,digest(ev)))

    def test_boundary_observation_counts(self):
        for offset in (14,15,16):
            p,pin,ev,_=deepcopy(self.b['open'])
            ev['units'][0]['trace']['blocks'][offset]['packet']=digest('different')
            report=check.compare(self.b['keep'],(p,pin,ev,digest(ev)))
            first=report['rows'][0]['change']
            self.assertEqual(first['at'],150)
            self.assertEqual(first['shared_prefix'],offset>15)
            self.assertEqual(first['loaded_switch'],offset>15)

    def test_different_dynamics_first(self):
        a,b=[deepcopy(s[2]['units'][0]) for s in (self.b['keep'],self.b['open'])]
        b['blocks'][14]['state']=digest('different')
        row=check.divergence(a,b,10,0)
        self.assertFalse(row['change']['shared_prefix'])
        b['blocks'][15]['grip']=a['blocks'][15]['grip']
        with self.assertRaises(ValueError):check.divergence(a,b,10,0)


if __name__=='__main__':
    unittest.main()
