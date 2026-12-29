"""Recheck archived CPU panels and the previously single-surface coverage gap."""
import unittest
import gzip
import json

import gate264 as g
import independent264 as reader

CPU = '101c0ab00208ca424c3028fe64d3ee13fac18f642d91b94e1f52d852fae86103'


class Archived(unittest.TestCase):
    def test_cpu_receipts(self):
        first = reader.read('cpu_pilot.json',reader.PILOT)
        self.assertEqual(first,g.panel(first['rows'],True))
        raw = gzip.decompress((g.HERE/'cpu.json.gz').read_bytes())
        doc = json.loads(raw)
        self.assertEqual(raw,g.encode(g.panel(doc['rows'],False))+b'\n')
        self.assertEqual(doc['rows'][:4],first['rows'])
        self.assertTrue(all(r['branches'][0]==r['branches'][1] for r in doc['rows']))
        self.assertEqual(len({r['branches'][0]['initial'] for r in doc['rows']}),180)
        self.assertEqual(min(min(doc['rows'][i]['branches'][0]['hits'][:4]) for i in doc['passed']),20)

    def test_workspace_interaction(self):
        doc = reader.read('cpu.json.gz',CPU)
        rejected = [i for i in range(180) if (g.scene(i).arena,g.scene(i).b)==('living','milk')]
        self.assertEqual(sorted(map(int,doc['rejected'])),rejected)
        self.assertEqual(len(rejected),5)
        for i in rejected:
            b = doc['rows'][i]['branches'][0]
            self.assertEqual(b['robot_contacts'],[1])
            self.assertTrue(113<b['drift_mm'][1]<133)
        summary = reader.check(CPU)
        self.assertEqual(summary['single_surface_candidates_with_added_table'],58)
        self.assertEqual(summary['eligible_meanings_by_history']['1'],[0,0,0,2,56])
        self.assertEqual(summary['qualified'],175)
        doc['passed'].append(rejected[0])
        self.assertRaises(ValueError,reader.recount,doc,reader.read('plan.json',reader.PLAN),False)


if __name__=='__main__':
    unittest.main()
