import unittest

import card162 as c


class Published(unittest.TestCase):
    def test_recount(self):
        report,windows=c.archived()
        self.assertEqual((report['fresh_calls'],report['commands'],report['new_physical_trials']),(864,8424,0))
        self.assertFalse(report['ood_eligible'])
        self.assertEqual(sum(x['adapted'][0][1] for x in windows.values()),13)
        self.assertEqual(sum(x['base'][0][1] for x in windows.values()),96)

    def test_matched_not_independent(self):
        report,_=c.archived()
        self.assertEqual(report['unmodified']['old_closed_loop'],{'n':12,'strict':3,'first':3})
        self.assertEqual(sum(arm['base']['old_closed_loop']['n'] for arm in report['arms']),24)
        for arm in report['arms']:
            self.assertEqual(arm['base']['all']['ticks'],arm['adapted']['all']['ticks'])
            self.assertEqual(arm['paired']['sign_ok']['better'],8)
