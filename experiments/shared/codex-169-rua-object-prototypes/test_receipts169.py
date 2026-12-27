from copy import deepcopy
import unittest

import card169 as c


class Receipts(unittest.TestCase):
    def test_coverage(self):
        d=c.checked()
        self.assertEqual((d['examples'],d['requests'],d['physical_trials']),(4,23,0))
        for camera in c.p.CAMERAS:
            for split in c.p.SPLITS:
                a,b=(d['views'][k][camera][split] for k in ('actual','reversed'))
                self.assertEqual(a['correct']['n']+b['correct']['n']+a['ties'],a['correct']['d'])
                self.assertEqual(a['pairs'],a['projection'])
                self.assertEqual(a['gray']['n'],0)
        main=d['views']['actual']['both']
        self.assertEqual(main['living_transfer']['pairs']['n'],8)
        self.assertEqual(main['main']['pairs']['n'],2)

    def test_no_result_recycling(self):
        doc=c.p.frozen(c.PLAN)
        rest=c.skill.read(c.HERE/'rest.json')
        with self.assertRaises(ValueError):
            c.p.check(rest,doc,'a'*64)
        bad=deepcopy(rest);bad['rows'][-1]=bad['rows'][0]
        with self.assertRaises(ValueError):
            c.p.check(bad,doc,c.PILOT)
