import unittest

import card191 as c


class FullComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pair = c.compare()
        cls.report = c.read(c.p.HERE/'card.json')

    def test_unique_counts_not_policy_replicates(self):
        self.assertEqual(c.sha(c.encode(self.report)),'4d6c0dc8fc0bdea850843919683faed45ee0bf4d4a99f284e0bfdd9f8dc369c0')
        self.assertEqual(c.sha(c.encode(self.pair)),'a2a672e7f131403bf3a29e72569456140d2b39e671a1e229742a3739e211ee13')
        self.assertEqual(self.pair['clean_atlas'],dict(semantics=210,added_semantics=0,workspaces=6,graphs=207,
             requests=1254,scene_tasks=1238,starts=211,previous_model_requests=2024,added_model_requests=480,
             model_requests=2504))

    def test_conditional_and_matched(self):
        s = self.report['scores']
        x = s['single']['all']
        self.assertEqual(x['strict_vs_tolerant'],dict(n=160,both=14,left_only=1,right_only=1,neither=144))
        self.assertEqual(x['events']['strict20']['n'],20)
        self.assertEqual(x['events']['lost_by_end']['n'],22)
        self.assertEqual(s['dual']['all']['targets_final_local'],[65,15,0])
        self.assertEqual(s['composition']['strict']['neither'],80)
        self.assertEqual(self.pair['panels']['single']['all']['strict'],
                         dict(n=160,both=3,left_only=16,right_only=12,neither=129))
        for label,n in [('single',160),('dual',80)]:
            panel = self.pair['panels'][label]
            self.assertEqual(sum(sum(x.values()) for x in panel['joint_failure_phase'].values()),n)
            for metric,all_counts in panel['all'].items():
                for k,total in all_counts.items():
                    self.assertEqual(total,sum(x[metric][k] for x in panel['by_workspace'].values()))
