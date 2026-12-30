from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_decision_limits as api


class Panel(unittest.TestCase):
    def test_all_information_limits_by_exhaustion(self):
        text = (0,1,0,1)
        views = (0,0,1,1)
        for bits in product((False,True),repeat=8):
            pairs = list(zip(bits[::2],bits[1::2]))
            counts = api.limits(pairs,text,views)
            for field,keys in [('constant',(0,)*4),('user_only',text),('images_only',views),('joint',(0,1,2,3))]:
                best = max(sum(pairs[i][mapping[keys[i]]] for i in range(4))
                           for mapping in product((0,1),repeat=len(set(keys))))
                self.assertEqual(best,counts[field]['wins'])

    def test_all_outcome_surfaces_and_stops(self):
        for table in product((False,True),repeat=4):
            options = [table[:2],table[2:]]
            for a,b in [('INVALID',None),*product(('false','true'),('INVALID','false','true'))]:
                wins = {k for k,x in enumerate(table) if x}
                first = set() if a=='INVALID' else {0,1} if a=='false' else {2,3}
                final = set() if b in ('INVALID',None) else {1,3} if b=='true' else {0,2}
                status = api.loss(options,a,b)
                if not wins:
                    self.assertEqual(status,'no_path')
                elif not wins&first:
                    self.assertEqual(status,'first_closed' if first else 'first_invalid')
                elif not wins&first&final:
                    self.assertEqual(status,'second_closed' if final else 'second_invalid')
                else:
                    self.assertEqual(status,'finished')

    def test_joint_not_necessarily_unique(self):
        bounds = api.limits([(True,False),(False,True)],['one']*2,['same']*2)
        self.assertEqual(bounds['per_position'],2)
        self.assertEqual(bounds['joint'],dict(classes=1,wins=1))
        self.assertRaises(ValueError,api.limits,[(True,None)],[0],[0])
        self.assertRaises(ValueError,api.limits,[(True,False)],[0],[])
        self.assertRaises(ValueError,api.loss,[(True,False),(False,True)],'INVALID','true')
        self.assertRaises(ValueError,api.loss,[(True,False),(False,True)],'true',None)

    def test_off_route_success_is_preserved(self):
        arms = {k:dict(strict=k=='reroute_b') for k in api.h.base.ARMS}
        cell = ((0,'ap-br','ap-br'),'u','rgb',arms,['false','false'],dict(strict=True))
        value = api.summarize([cell],'strict')
        self.assertEqual(value['partition']['finished'],1)
        self.assertEqual(value['off_route_success'],1)
        self.assertEqual(value['requested_second']['losses'],1)
        self.assertEqual(value['requested_second']['bounds']['per_position'],0)
        self.assertRaises(ValueError,api.summarize,[(*cell[:-1],dict(strict=False))],'strict')

    def test_reject_selftest_or_untrusted_panel(self):
        self.assertRaises(ValueError,api.classic,'selftest',[])
        self.assertRaises(ValueError,api.external,{},'0'*64,'1'*64)
        self.assertRaises(ValueError,api.diagnose,'transfer',[],[],[])
        self.assertFalse({'libero','mujoco','robosuite','torch'}&sys.modules.keys())


if __name__=='__main__':
    unittest.main()
