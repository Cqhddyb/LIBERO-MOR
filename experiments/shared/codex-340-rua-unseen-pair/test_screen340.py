from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen340 as a


class Inputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = a.sources()
        cls.scene = a.r.scene(3,5)
        cls.pos = next(i for i,r in enumerate(cls.data['sightlines']['rows'])
                       if r['start_id']==cls.scene.start(2)['start_id'])

    def test_receipt(self):
        doc = a.audit(self.data)
        self.assertEqual(doc, a.q.read(a.HERE/'exclusions.json'))
        self.assertEqual([j['request_id'][-6:] for j in doc['excluded']], ['s0--ap','s0--ar','s2--ap','s2--ar'])
        self.assertEqual((doc['issued'],doc['success_rate']), (0,None))
        for row in doc['starts']:
            self.assertEqual(list(row['violations']),list(a.LIMITS))
            for finding in row['violations'].values():
                self.assertEqual(list(finding),['milk'])

    def test_inclusive_limits(self):
        row = deepcopy(self.data['sightlines']['rows'][self.pos])
        for k,v in a.LIMITS.items():
            row[k] = [float(v)]*5
        row['hits'] = [12]*4+[0]
        self.assertFalse(a.geometry(row,self.scene.objects))
        row['hits'][0] = 11
        self.assertEqual(a.geometry(row,self.scene.objects), {'sightline':{'cream_cheese':11}})

    def test_refuse_missing_or_inconsistent(self):
        for case in ('trace','end','hits','missing','summary','selected'):
            with self.subTest(case=case), self.assertRaises(ValueError):
                data = deepcopy(self.data)
                rows = data['sightlines']['rows']
                summary = data['sightlines']['summary']
                row = rows[self.pos]
                if case in ('trace','end'):
                    row[case] = '0'*64
                elif case=='hits':
                    del row['hits']
                elif case=='missing':
                    rows.pop(self.pos)
                elif case=='summary':
                    summary['failures'][row['start_id']].pop()
                else:
                    summary['screened_indices'][self.scene.id].append(2)
                a.audit(data)
