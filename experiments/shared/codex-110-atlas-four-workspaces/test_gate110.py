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

class Dispatch(unittest.TestCase):
    def test_disjoint_dispatch(self):
        from run110 import dispatch, branch, SHARDS
        plan, proof = dispatch()
        self.assertEqual(len(proof['new_slots']), 76)
        self.assertEqual(proof['reused_slots'], [4, 5, 6, 7])
        new = set()
        for shard in range(SHARDS):
            for i in proof['new_slots'][shard::SHARDS]:
                trial, key, pair = branch(plan, proof, i)
                self.assertFalse(admission.reasons(trial.scene, trial.init, pair))
                self.assertNotIn(key, new)
                new.add(key)
        self.assertEqual(len(new), 76)
        for k in [-1, 4, 5, 6, 7, 80, True]:
            with self.assertRaises(ValueError):
                branch(plan, proof, k)

class Portability(unittest.TestCase):
    def test_secondary_machine_partition(self):
        from resume110 import platforms, dispatch, split
        plan, proof = dispatch()
        secondary = platforms(plan, proof)
        self.assertEqual([k for k, pair in enumerate(zip(proof['rows'], secondary['rows']))
                          if pair[0] != pair[1]], [10, 11, 12, 13, 14])
        groups = split(plan, proof)
        self.assertEqual(groups['reference'], list(range(40, 60)))
        self.assertEqual(sorted(groups['reference']+groups['alternate']+[0]+proof['reused_slots']), list(range(80)))
        bad = deepcopy(proof)
        bad['rows'][0]['cpu'][0]['trace'] = 'f'*64
        with self.assertRaises(ValueError):
            split(plan, bad)

    def test_foreign_pid_stop(self):
        from resume110 import exclusive
        from types import SimpleNamespace
        from unittest.mock import patch
        client = SimpleNamespace(proc=SimpleNamespace(pid=12))
        with patch('subprocess.check_output', side_effect=['12\n', '12\n14\n', '']):
            self.assertTrue(exclusive(client, 2))
            self.assertFalse(exclusive(client, 2))
            self.assertFalse(exclusive(client, 2))
