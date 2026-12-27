import unittest
import gate175 as g


class Admission(unittest.TestCase):
    def test_rooms(self):
        trials = [g.trial(room,i,k) for room in g.ROOMS for i in range(5) for k in g.GOALS]
        self.assertEqual(len({t.key(policy='test',adapter='test',reset_seed=0,budget=280) for t in trials}),40)
        self.assertEqual(len({t.scene.start(t.init)['start_id'] for t in trials}),10)
        for args in [('living',0,'ap'),('study',5,'br'),('kitchen',0,'ap-br')]:
            with self.assertRaises(ValueError):
                g.trial(*args)

    def test_pairing(self):
        a,b = g.sensor.CAMERAS
        v = {k:dict(fields=dict.fromkeys(g.sensor.FIELDS,'0'*64),roundtrip_px=1e-8,valid_depth=65536)
             for k in (a,b)}
        with self.assertRaises(ValueError):
            g.views_ok(v)
        v[b]['fields'].update(color='1'*64,T='2'*64)
        g.views_ok(v)
        v[b]['fields']['fingers']='1'*64
        with self.assertRaises(ValueError):
            g.views_ok(v)
