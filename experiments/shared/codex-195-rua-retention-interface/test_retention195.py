from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_retention as metric


class Retention(unittest.TestCase):
    def setUp(self):
        self.plan,self.rows = metric.demo()
        self.pin = metric.digest(self.plan)
        self.a,self.b = self.plan['cases'][0]['targets']

    def score(self):
        return metric.score(self.plan,self.pin,self.rows)

    def test_orders_are_paired_not_independent(self):
        d = self.score()
        self.assertEqual(d['paired_strict'],dict(both=0,left_only=0,right_only=1,neither=0))
        self.assertEqual(d['by_order']['all']['retention'],.5)
        self.assertEqual(d['by_order']['all']['second_final'],2)
        self.assertEqual(d['by_order']['sentence']['lost'],1)
        self.rows.reverse()
        self.assertEqual(self.score(),d)

    def test_no_opportunity_not_zero(self):
        self.rows[0]['events'][self.a] = '0'*280+'3'*280
        v = self.score()['by_order']['sentence']
        self.assertEqual((v['strict'],v['retained'],v['lost']),(1,0,0))
        self.assertIsNone(v['retention'])
        self.assertEqual(v['endpoints']['both'],1)
        self.assertEqual(v['endpoints_given_first']['both'],0)

    def test_distinguish_strict_from_local(self):
        self.rows[1]['end_contact'] = True
        v = self.score()['by_order']['reverse']
        self.assertEqual((v['strict'],v['endpoints']['both']),(0,1))
        self.rows[1]['end_contact'] = False
        self.rows[1]['events'][self.a] = '1'*560
        v = self.score()['by_order']['reverse']
        self.assertEqual((v['strict'],v['endpoints']['both']),(1,0))
        self.rows[1]['events'][self.a] = '3'*559+'7'
        self.assertRaises(ValueError,self.score)

    def test_changed_budget_and_traces(self):
        old = self.rows[0]
        for change in [dict(return_tick=281),dict(horizon=560.),dict(end_contact=1),dict(start='0'*64),
                       dict(arm=self.rows[1]['arm']),dict(motion=self.rows[1]['motion']),dict(done=True),
                       dict(events={self.a:'0'*560}),dict(events={self.a:'1'*559,self.b:'1'*560}),
                       dict(events={self.a:'8'*560,self.b:'1'*560})]:
            self.rows[0] = dict(old,**change)
            self.assertRaises(ValueError,self.score)
        self.rows.pop()
        self.assertRaises(ValueError,self.score)

    def test_changed_pin_or_duplicate_request(self):
        case = self.plan['cases'][0]
        case['targets'].reverse()
        self.assertRaises(ValueError,self.score)
        self.plan['cases'].append(dict(case,request='b'*64,sentence='a'*64,reverse='d'*64))
        self.assertRaises(ValueError,metric.index,self.plan)
