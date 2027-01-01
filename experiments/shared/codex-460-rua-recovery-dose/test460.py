from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dose460 as d
import run460 as run


class Dose(unittest.TestCase):
    def test_tail_not_extra_budget(self):
        self.assertEqual(d.blocks(list(range(14)), 'S'),[0,1,2,3,4,5,6,7,7,8,9,10,11,12])
        self.assertEqual(d.blocks(list(range(14)), 'L'),[0,1,2,3,4,5,6,7,6,7,8,9,10,11])

    def test_no_solution_is_not_a_decision_error(self):
        self.assertEqual(d.opportunity(False,True,False),'only_short')
        self.assertEqual(d.opportunity(False,False,False),'none_of_three')
        self.assertEqual(d.opportunity(False,True,True),'long_only_in_menu')
        self.assertEqual(d.opportunity(True,False,True),'either')
        with self.assertRaises(ValueError):
            d.opportunity(False,None,False)

    def test_denominators(self):
        self.assertEqual(d.compare([True,False,False],[False,True,False]),dict(saved=[1,2],harmed=[1,1]))
        self.assertEqual(d.compare([False],[True])['harmed'],[0,0])

    def test_authority(self):
        plan = d.read(d.HERE/'plan.json')
        for phase,n in zip(d.PHASES,(12,36)):
            permit = run.permit(plan,phase,'1'*64)
            self.assertEqual(len(set(permit['keys'])),n)
            self.assertFalse(set(permit['keys'])&set(plan['phases'][phase]['new']['A1']))

    def test_truncate_or_wrong_owner(self):
        head = dict(blocks=[dict(applied=i) for i in range(14)])
        tr = dict(blocks=[dict(applied=i,writer='direct' if j>=8 else 'skill')
                          for j,i in enumerate(d.blocks(list(range(14)),'L'))],grants=[{}]*8)
        d.fixed(tr,head,'L')
        self.assertRaises(ValueError,d.fixed,tr,head,'S')
        tr['blocks'][8]['writer'] = 'skill'
        self.assertRaises(ValueError,d.fixed,tr,head,'L')

    def test_missing_side(self):
        self.assertRaises(ValueError,d.summarize,[dict(pair='fixture',side=1)])
        self.assertRaises(ValueError,d.summarize,[dict(pair='fixture',side=1)]*2)


if __name__=='__main__':
    unittest.main()
