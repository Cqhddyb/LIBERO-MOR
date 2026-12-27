from copy import deepcopy
import unittest

from gate110 import admission, base, graphs, locked


class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = locked()
        cls.scene = base.sim.SCENE
        archive = base.camera()
        cls.source = dict(start_id=cls.scene.start(0)['start_id'], cpu=archive['cpu'][0], gpu=archive['gpu'][0])

    def test_overlap(self):
        rows = graphs(self.plan)
        self.assertEqual((len(rows), sum(r[2] for r in rows)), (20, 1))
        self.assertEqual([j['slot'] for j in self.plan['jobs'] if j['reuse']], [4, 5, 6, 7])
        self.assertEqual({r[0].arena for r in rows}, {'main', 'kitchen', 'living', 'study'})

    def test_start_identity(self):
        self.assertEqual(admission.reasons(self.scene, 0, self.source), [])
        with self.assertRaises(ValueError):
            admission.reasons(self.scene, 1, self.source)
        with self.assertRaises(ValueError):
            admission.reasons(graphs(self.plan)[0][0], 0, self.source)

    def test_pair(self):
        for field, value, why in [('pixels', [2]*5, 'pixels'), ('samples', 4, 'camera_setup'),
                                  ('trace', 'a'*64, 'cpu_mismatch')]:
            bad = deepcopy(self.source)
            bad['gpu'][1][field] = value
            self.assertIn(why, admission.reasons(self.scene, 0, bad))
        bad = deepcopy(self.source)
        bad['gpu'][0]['rgb']['agentview'] = '0'*64
        self.assertIn('image_mismatch', admission.reasons(self.scene, 0, bad))

    def test_geometry(self):
        bad = deepcopy(self.source)
        bad['cpu'][1]['hits'][0] = 0
        self.assertIn('sightline', admission.reasons(self.scene, 0, bad))
        bad['cpu'][1]['trace'] = '1'*64
        with self.assertRaises(ValueError):
            admission.reasons(self.scene, 0, bad)
