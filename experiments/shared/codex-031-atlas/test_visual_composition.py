import unittest
from test_robot_witness import sample
import visual_composition as v


class Controls(unittest.TestCase):
    def test_route_is_public(self):
        p = dict(locations=dict(plane=.87,orientation=[0.,1.,0.,0.],chocolate_pudding=[-.2,.12],
                               cream_cheese=[-.2,-.12],basket=[.03,.19],plate=[.03,-.19]))
        a,b = [v.programs(p,g) for g in v.BRANCHES]
        self.assertEqual(a[0][:7],b[0][:7])
        self.assertEqual(a[1][:7],b[1][:7])
        self.assertEqual(a[0][-1][:2],b[1][-1][:2])
        self.assertEqual(a[1][-1][:2],b[0][-1][:2])
        with self.assertRaises(ValueError): v.programs({'missing':'basket'},v.BRANCHES[0])
        with self.assertRaises(ValueError): v.programs(p,'ap-bp')

    def test_coverage_and_paired_opportunity(self):
        rows = []
        for i,g in v.PLAN:
            data = dict(physical=sample(g),pick=['a'*64]*2,first=['b'*64]*2)
            rows.append(dict(key=v.key(i,g),init=i,goal=g,data=data,replay=v.sha(v.encode(data))))
        report = v.report(rows)['summary']
        self.assertEqual((report['dev']['both_witnessed'],report['other']['both_witnessed']),(1,4))
        self.assertEqual(report['all']['first_matches_atomic'],0)
        rows[0]['data']['pick'][0]='3'*64
        with self.assertRaises(ValueError): v.report(rows)
        rows[0]['replay']=v.sha(v.encode(rows[0]['data']))
        self.assertEqual(v.report(rows)['summary']['all']['both_witnessed'],4)
        with self.assertRaises(ValueError): v.report(rows[::-1])
        with self.assertRaises(ValueError): v.report(rows[:-1])


if __name__ == '__main__': unittest.main()
