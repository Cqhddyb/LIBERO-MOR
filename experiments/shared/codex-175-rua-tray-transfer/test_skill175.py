import unittest

import skill175 as s


class Availability(unittest.TestCase):
    def test_partial(self):
        missing = {'cream_cheese':'blue_box','wooden_tray':'wooden_tray'}
        p = dict(found=dict(chocolate_pudding=[0.,0.],plate=[.2,0.]),missing=missing,plane=.9,orientation=[0.,1.,0.,0.])
        for room in s.ROOMS:
            trials = [s.trial(room,0,g) for g in s.GOALS]
            self.assertEqual([s.failures(t,missing) for t in trials],
                             [[],['wooden_tray'],['blue_box'],['blue_box','wooden_tray']])
            self.assertEqual(len(s.targets(trials[0],p)),14)
            for t in trials[1:]:
                with self.assertRaises(ValueError):
                    s.targets(t,p)
        p['found']['cream_cheese'] = [0.,0.]
        with self.assertRaises(ValueError):
            s.validate(p)

    def test_no_hidden_fallback(self):
        t = s.trial('kitchen',0,'ap')
        self.assertEqual(s.failures(t,'no_plane'),['no_plane'])
        for m in ('unknown',{'plate':'blue_box'},{'goal':'plate'}):
            with self.assertRaises(ValueError):
                s.failures(t,m)
        with self.assertRaises(ValueError):
            s.targets(t,dict(unavailable='plane_disagreement'))
