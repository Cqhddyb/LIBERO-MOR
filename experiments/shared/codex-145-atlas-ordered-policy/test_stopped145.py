import unittest

import stopped145 as s


class Stopped(unittest.TestCase):
    def test_no_score(self):
        r = s.check()
        self.assertEqual(s.sha(s.encode(r)),'56227c6a6e21a0fa52265d0f8edded037475b0e71e575087863b5ab6e44d2189')
        self.assertEqual(r['status_counts'],dict(verified=39,physics_warning=3,not_dispatched=6))
        self.assertEqual([i['slot'] for i in r['inventory'] if i['receipt'] is None],[34,35,41,*range(42,48)])
        self.assertEqual(r['verified_outside_complete_groups'],[32,33,40])
        self.assertIsNone(r['primary_score'])
        self.assertIsNone(r['full_run_cost'])
        self.assertEqual(r['verified_only_cost']['calls'],39*47)
        x = r['complete_groups_only']
        self.assertEqual(x['order'],{'missing':18})
        self.assertIsNone(x['opportunities']['ordered_successes'])
        self.assertEqual(x['opportunities']['eligible_orders'],0)

    def test_missing_or_duplicate_does_not_recount(self):
        rows = s.ledger()
        self.assertRaises(ValueError,s.describe,rows[:-1])
        self.assertRaises(ValueError,s.describe,rows+[rows[0]])
        self.assertRaises(ValueError,s.describe,rows[:34]+[rows[33]]+rows[35:])
        # Never route the 9 complete groups through the 12-group score path.
        self.assertRaises(ValueError,s.c.summarize,[rows[i:i+4] for i in [*range(0,32,4),34]])


if __name__=='__main__':
    unittest.main()
