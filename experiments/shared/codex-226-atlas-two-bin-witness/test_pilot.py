import unittest

import independent226 as other
import run226 as run


class Pilot(unittest.TestCase):
    def test_pilot_evidence(self):
        docs = run.read(run.HERE/'pilot.json')
        flags = [run.inspect(i,row) for i,row in enumerate(docs)]
        other_check = other.verify(False)
        self.assertEqual(other_check['verdicts'],run.sha(run.encode(flags)))
        self.assertEqual([x['first_strict'] for x in flags],[512,512,512,511])
        self.assertEqual(other_check['balanced_graphs'],2)
        self.assertEqual(other_check['both_surfaces'],1)

    def test_pilot_opposite_assignment(self):
        row = run.read(run.HERE/'pilot.json')[0]
        row['ticket'] = run.ticket(1)
        flags = other.count(1,run.job(1),row)
        self.assertEqual(flags,run.inspect(1,row))
        self.assertFalse(flags['witnessed'])
        self.assertTrue(flags['reversed_predicate'])
