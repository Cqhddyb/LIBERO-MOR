from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card310 as c


class Contrasts(unittest.TestCase):
    def test_equal_goal_not_per_direction(self):
        groups = {'x':dict(low={'a':'a1'},table={'s':'x1','t':'x2'}),
                  'y':dict(low={'b':'b1','c':'c1'},table={'s':'y1','t':'y2','u':'y3','v':'y4'}),
                  'z':dict(low={},table={'s':'z1','u':'z2'})}
        low = {k:dict(strict=k!='c1') for k in ('a1','b1','c1')}
        table = {k:dict(strict=not k.startswith('x')) for g in groups.values() for k in g['table'].values()}
        score = c.goal_table(groups,low,table,'strict')
        self.assertEqual(score['equal_goal_sr'],2/3)
        self.assertEqual(score['matched'],dict(goals=2,unmatched=1,low=.75,table=.5,delta=-.25,
                                                higher=1,lower=1,equal=0))
        self.assertEqual(score['all_four'],dict(n=1,yes=1,rate=1.))
        self.assertIsNone(score['details']['z']['change'])
        table.pop('x1')
        self.assertRaises(ValueError,c.goal_table,groups,low,table,'strict')

    def test_project_artificial(self):
        bank = c.references()
        self.assertEqual(c.pin(bank),'91700623ff449d15251ced231f8e1cd7657e72effe306bf7eefc71e679d33d2a')
        clock = dict(wall_s=30.,sim_s=28.,wall_minus_sim_s=2.,blocked_s=1.)
        example = dict(strict=False,tolerant=True,first_strict=None,followed=False,strict20=None,lost=None,
                       other_run3=False,local=dict(first=[None,None],last=[False,False]))
        items = {m:[dict(request=r['request'],event=example,clock=clock) for r in c.locked()['rows']] for m in c.BLOCKS}
        result = c.summarize(items,bank)
        x = result['policies']['molmo']
        self.assertEqual(x['groups']['all']['strict_by_tolerant']['tolerant_only'],328)
        self.assertEqual(x['groups']['all']['both_directions']['tolerant']['yes'],164)
        self.assertIsNone(x['groups']['all']['held_next20']['rate'])
        self.assertEqual(x['coverage']['tolerant']['all_four']['yes'],64)
        self.assertEqual(x['coverage']['strict']['matched']['goals'],82)
        self.assertEqual(result['paired_requests']['strict']['neither'],328)
        items['molmo'].reverse()
        self.assertRaises(ValueError,c.summarize,items,bank)

    def test_no_interim(self):
        data = dict(first={})
        self.assertRaises(ValueError,c.complete,data,c.pin(data))


if __name__=='__main__':
    unittest.main()
