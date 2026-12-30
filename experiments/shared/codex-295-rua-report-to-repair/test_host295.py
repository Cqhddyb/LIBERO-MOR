"""Synthetic deliberately crossed cases. No archived model questions or simulator required."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_report_repair as r


class Opportunity(unittest.TestCase):
    def setUp(self):
        u,v = r.GOALS
        self.selected = {(5,u):v,(5,v):u}
        self.grid,self.log = {},{}
        for i,(goal,tool,answer) in enumerate([(u,u,'continue'),(u,v,'misplaced'),(v,u,'continue'),(v,v,'invalid')]):
            k = 5,goal,tool
            state = 'ready' if goal==tool else 'wrong_bin'
            self.log[k] = state,False,answer
            self.grid[k] = {arm:dict(start=state,strict=(goal==tool)==(arm=='keep'),
                            witnessed=(goal==tool)==(arm=='keep') and i!=1)
                            for arm in ('keep','both','reroute_b','regrasp_a')}

    def score(self):
        return r.grade(r.records(self.grid,self.log),self.selected)

    def test_strict_without_proof(self):
        f = self.score()['forced']
        self.assertEqual(f['strict']['paired_gain'],1)
        self.assertEqual(f['strict']['paired_loss'],1)
        self.assertEqual(f['witnessed']['paired_gain'],0)
        self.assertEqual(f['both_prefixes'],dict(strict=1,witnessed=0))
        self.assertEqual(f['wrong']['basket']['reported'],1)
        self.assertEqual(f['witnessed']['capture_fraction'],[0,1])

    def test_no_opportunity_is_not_zero(self):
        self.selected = dict(zip(self.selected,('INVALID','ap-bp'),strict=True))
        q = self.score()['selected']
        self.assertEqual((q['n'],q['no_dispatch'],q['unobserved_shared'],q['observed']),(2,1,1,0))
        self.assertIsNone(q['strict']['capture_fraction'])

    def test_invalid_is_not_continue(self):
        g = self.score()['forced']
        self.assertEqual(g['strict']['lost_to_abstain_or_invalid'],1)
        self.assertEqual(g['strict']['report_stop'],1)
        self.assertEqual(g['actions']['invalid'],1)

    def test_unmatched(self):
        self.log.pop(next(iter(self.log)))
        self.assertRaises(ValueError,self.score)

    def test_false_trigger(self):
        self.log[next(iter(self.log))] = ('ready',True,'misplaced')
        out = self.score()['forced']
        self.assertEqual(out['strict']['lost_to_reversal'],1)
        self.assertEqual(out['false_trigger'],1)

    def test_first_tool_not_enough(self):
        self.log[next(iter(self.log))] = ('wrong_bin',False,'continue')
        self.assertRaises(ValueError,self.score)


if __name__=='__main__':
    unittest.main()
