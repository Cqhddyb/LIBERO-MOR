from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pads487 as p


class Receipts(unittest.TestCase):
    def test_real_control_tables(self):
        self.assertEqual(len(p.references()),10)
        data = p.read(p.HERE/'pads.json')
        self.assertEqual(p.digest(p.encode(data)),'e4ec0df7dcaa867c57a163bbdf5f64d8f0d0dbad898f025dffbb1d418f1f68b1')
        r = p.report(data)
        self.assertEqual((r['overlap']['detected'],r['gap']['false_indications']),(40,0))
        for name in p.BASE:
            x = p.read(p.HERE/(name+'.json'))
            s = p.audit.audit(x,name)
            for k in s.values():
                self.assertEqual(k['terminal_matches'],k['holds'])
                self.assertEqual(k['correct_atoms'],k['holds'])
                self.assertEqual(k['retained_a']+k['retained_b'],2*k['starts'])
                self.assertEqual(k['sensor_raw'],0)  # failed initial fixture stays visible
            for r in x['rows']:
                self.assertTrue(all(z['detected'] and not z['raw'] for z in r['sensor'].values()))

    def test_refuse_cross_binding(self):
        doc = p.read(p.HERE/'pads.json')
        fake = deepcopy(doc)
        fake['rows'][0]['handover'] = fake['rows'][1]['handover']
        with self.assertRaises(ValueError):
            p.report(fake)
        bad = p.read(p.HERE/'pilot.json')
        bad['rows'][0]['cases']['full_a']['b']['strict'] = True
        with self.assertRaises(ValueError):
            p.audit.audit(bad,'pilot')
