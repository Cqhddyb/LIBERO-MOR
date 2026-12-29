from pathlib import Path
import copy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reset257 as r
import audit257 as audit


class TestEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = audit.entry.inventory('pilot')

    def setUp(self):
        self.rows = []
        for key, row in self.panel.items():
            ref = row['expected']
            state = dict(trace=ref['trace'], end=ref['end'], mm=0., degrees=0., moving=[],
                         contact=[], true_predicates=[], off_surface=[])
            self.rows.append(dict(request=key, state=state, seed=ref['seed'], bddl=ref['bddl'],
                                  predicates=row['task']['predicates']))

    def test_no_score(self):
        card = r.recount(self.panel,self.rows)
        self.assertEqual((card['exact_pairs'],card['camera_gate'],card['score']), (6,None,None))

    def test_one_bit_or_unstable(self):
        for name, value in [('trace','f'*64),('end','0'*64),('mm',5.01),('true_predicates',[0]),
                            ('contact',[[0,1]]),('off_surface',[2])]:
            rows = copy.deepcopy(self.rows)
            rows[-1]['state'][name] = value
            card = r.recount(self.panel,rows)
            self.assertEqual((card['exact'],card['exact_pairs'],card['cpu_gate']), (11,5,False))

    def test_missing_and_swapped(self):
        for rows in (self.rows[:-1], self.rows[::-1], self.rows[1:]+self.rows[:1], self.rows[:1]*12):
            with self.assertRaises(ValueError):
                r.recount(self.panel,rows)

    def test_missing_sensor_or_nan(self):
        for name,value in [('trace',None),('mm',True),('degrees',float('nan')),('contact',None)]:
            rows = copy.deepcopy(self.rows)
            rows[1]['state'][name] = value
            with self.assertRaises(ValueError):
                r.recount(self.panel,rows)

    def test_direction(self):
        self.rows[0]['predicates'] = self.rows[1]['predicates']
        with self.assertRaises(ValueError):
            r.recount(self.panel,self.rows)
