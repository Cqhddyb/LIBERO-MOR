from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import audit408
import vla_diag_atlas_panel_census as c


class Census(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = c.load()[0]['rows']

    def pair(self,axis):
        k = next(r['start'] for r in self.rows if r['axis']==axis)
        return deepcopy([r for r in self.rows if r['start']==k])

    def test_double_count(self):
        x,y = self.pair('sorting')
        a = deepcopy(x)
        a['request'] = 'fake'
        a['relations'].reverse()
        self.assertEqual(c.meaning(a),c.meaning(x))
        with self.assertRaises(ValueError):
            c.validate([x,y,a])
        a['start'] = 'renamed'
        with self.assertRaises(ValueError):
            c.validate([x,y,a])

    def test_order_is_distinct(self):
        a,b = self.pair('order')
        self.assertNotEqual(c.meaning(a),c.meaning(b))
        g = c.counts([a,b])
        self.assertEqual((g['meanings'],g['unordered_relations'],g['starts']),(2,1,1))

    def test_subset_keeps_pairs(self):
        a,b = self.pair('reference')
        x,y = a['request'],b['request']
        self.assertEqual(c.subset(self.rows,[y,x]),[b,a])
        for ids in ([],[x],[x,y,x],['unknown']):
            with self.assertRaises(ValueError):
                c.subset(self.rows,ids)

    def test_roles_and_provenance(self):
        a,b = self.pair('mover')
        a['models'] = ['tbd']
        with self.assertRaises(ValueError):
            c.validate([a,b])
        a['models'] = []
        a['relations'][0][1] = 'unknown'
        with self.assertRaises(ValueError):
            c.validate([a,b])

    def test_relational_recount(self):
        self.assertEqual(audit408.verify(),audit408.CARD)


if __name__=='__main__':
    unittest.main()
