from copy import deepcopy
import unittest

import capture171 as c
from vla_diag_rua_freshness import Stamp, deliver


class CaptureTest(unittest.TestCase):
    def test_wrong_episode_sensor_or_delivery_is_rejected(self):
        stamp = Stamp.capture('one','profile','front',220,b'bytes')
        ok = dict(episode='one',profile='profile',sensor='front',tick=220)
        self.assertEqual(deliver(stamp,b'bytes',**ok), b'bytes')
        for field, value in [('episode','two'),('profile','other'),('sensor','wrist'),('tick',219),
                             ('tick',240),('tick',220.0),('planned_age',False),('planned_age',-1)]:
            with self.assertRaises(ValueError):
                deliver(stamp,b'bytes',**{**ok,field:value})
        with self.assertRaises(ValueError):
            deliver(stamp,b'wrong',**ok)

    def test_only_exact_planned_age_is_allowed(self):
        stamp = Stamp.capture('one','p','opening',220,b'q')
        kw = dict(episode='one',profile='p',sensor='opening',tick=240)
        self.assertEqual(deliver(stamp,b'q',planned_age=20,**kw),b'q')
        for age in (0,1,19,21,240,241):
            with self.assertRaises(ValueError):
                deliver(stamp,b'q',planned_age=age,**kw)

    def test_roster(self):
        roster = [c.spec(i) for i in range(20)]
        self.assertEqual(c.sha(c.encode(roster)),'fabc81cff3d8ba9a14188ac804409caedbc6bd66386dac76adeaef2eea96e4fe')
        self.assertEqual(len({key for s in roster for key in s['jobs']}), 80)
        for bad in (True,20,-1,0.0):
            with self.assertRaises(ValueError):
                c.spec(bad)

    def test_receipt_binding(self):
        pixels = b'a'*(256*256*3)
        r = dict(spec=c.spec(0),earlier=dict(tick=220,opening=.5,rgb=[c.sha(pixels)]*2))
        c.check(0,r,pixels*2)
        with self.assertRaises(ValueError):
            c.check(1,r)
        for k,value in [('tick',240),('tick',220.0),('opening',True),('opening',1.01),('rgb',['a','b'])]:
            d = deepcopy(r)
            d['earlier'][k] = value
            with self.assertRaises(ValueError):
                c.check(0,d)
        with self.assertRaises(ValueError):
            c.check(0,r,b'wrong')
