from copy import deepcopy
import unittest

import card160 as c
from card160 import r


class ExactReplay(unittest.TestCase):
    def test_full_accounting(self):
        card = c.check()
        self.assertEqual(card['new_policy_calls'],0)
        self.assertEqual(card['new_policy_trials'],0)
        for name,n in [('transport',178),('physics',8)]:
            v = card[name]
            self.assertEqual(v['sources'],n)
            self.assertEqual(len(v['workspace_sources']),4)
            self.assertEqual(v['physical_matches'],0 if name=='transport' else 32)
            self.assertEqual(v['ticks'],n*4*560)
            self.assertEqual(v['tickets'],n*4*48)
            self.assertEqual(v['stale_rejections'],4*n)
            self.assertEqual(v['grants'],n*96)
            self.assertEqual(v['with_ticks_left'],n*94)
            self.assertEqual(v['terminal_grants'],2*n)
            for path in r.audit.PATHS:
                self.assertEqual(v['by_path'][path]['grants'],n*24*path.count('S'))

    def test_missing_or_crossed(self):
        p,z = c.parts()
        self.assertRaises(ValueError,r.check,p[:-1],True)
        self.assertRaises(ValueError,r.check,z[::-1],False)
        for field,value in [('tickets',47),('ticks',561),('split_tail','0'*64),('elapsed_ns',0),
                            ('stale_rejected',False),('returned',24),('path','SD')]:
            candidate = deepcopy(p)
            candidate[0]['run'][field] = value
            self.assertRaises(ValueError,r.check,candidate,True)
        p[-1]['proof'] = None
        self.assertRaises(ValueError,r.check,p,True)

    def test_time_is_bound_but_not_compared(self):
        p,z = c.parts()
        p[0]['run']['elapsed_ns'] += 1
        self.assertRaises(ValueError,c.build,p,z)
