import unittest

import card150 as c


class BudgetCard(unittest.TestCase):
    def setUp(self):
        self.pilot = c.skill.read(c.HERE/'pilot.json')
        self.rows = [c.detail(r)['cost'] for r in self.pilot['rows']]

    @staticmethod
    def score(rows):
        return c.timed_report(rows,horizon=280,hz=20,limit_ns=c.r.LIMIT)

    def test_deadline_is_not_truth(self):
        s = self.score(self.rows)
        self.assertEqual((s['strict_among_complete']['n'],s['strict_without_accepted_answer']),(2,1))
        self.assertEqual((s['accepted']['n'],s['verified_and_reported']),(2,1))
        self.assertEqual(s['accepted_only']['opportunities'],2)
        self.assertEqual(s['totals']['expired'],2)
        self.assertEqual(s['simulated_seconds'],56.)
        self.assertEqual(self.score(self.rows[::3])['accepted_only']['physical']['rate'],None)

    def test_unknown_and_missing_are_distinct(self):
        truncated = dict(self.rows[0],ticks=200,strict=None,final=None)
        s = self.score([truncated])
        self.assertIsNone(s['strict_among_complete']['rate'])
        self.assertEqual(s['physical_unknown'],1)
        self.assertEqual(s['statuses'],dict(no_terminal_ticket=1))
        self.assertRaises(ValueError,self.score,[dict(truncated,strict=False)])
        self.assertRaises(ValueError,self.score,[dict(truncated,ticks=280)])
        self.assertRaises(ValueError,self.score,[dict(truncated,final=self.rows[0]['final'])])
        self.assertRaises(ValueError,self.score,[dict(truncated,call_ns=truncated['wall_ns'])])
        self.assertRaises(ValueError,self.score,[truncated,truncated])
        self.assertRaises(ValueError,self.score,[])

    def test_reject_restamping(self):
        row = self.rows[0]
        for changed in (dict(elapsed_ns=1),dict(status='received',choice='DONE'),dict(control_ns=1),
                        dict(wall_reached=False),dict(choice='FAILED'),dict(frame=279)):
            self.assertRaises(ValueError,self.score,[dict(row,final=dict(row['final'],**changed))])

    def test_workload_requires_both_calls(self):
        a,b = [c.detail(x) for x in self.pilot['rows'][:2]]
        self.assertEqual(c.paired([(a,b)])['same_workload'],1)
        self.assertEqual(c.paired([(dict(a,terminal_request=False),b)])['same_workload'],0)
        self.assertEqual(c.paired([(dict(a,motion_done=False),b)])['both_completed'],0)
        s = c.paired([(dict(a,decision='RETRY'),b)])
        self.assertEqual((s['decision_differences'],s['same_full_motion']),(1,0))
        self.assertEqual(s['opportunity']['accepted'],dict(cache_only=1))


if __name__=='__main__':
    unittest.main()
