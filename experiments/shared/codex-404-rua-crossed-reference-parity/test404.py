"""Synthetic checks only: no interaction with a test policy or simulator."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import fit404 as f
import direct


class TestSplit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cat = f.h.catalog(ARCHIVE)
        cls.a = f.select(cat,f.TRAIN)
        cls.b = f.select(cat,f.TEST)

    def test_no_test_demos(self):
        for i in f.TEST:
            with self.assertRaises(ValueError):
                f.previous(Path(),i)

    def test_split(self):
        counts = f.split(self.a,self.b)
        self.assertEqual(counts['signs'],{'near':8,'far':8})
        with self.assertRaises(ValueError):
            f.split(self.a,self.a)
        for key in ('seed','requests','screen'):
            other = deepcopy(self.b)
            other[0][key] = self.a[0][key]
            with self.assertRaises(ValueError):
                f.split(self.a,other)

    def test_template(self):
        for i in f.TRAIN:
            for side in (0,1):
                row,_ = f.read400.task.generate(i,side)
                names = [f.read400.task.atlas.label(k) for k in row['semantic']]
                m,r = direct.parse(row['instruction'])
                self.assertEqual([direct.MOVERS[m],direct.REFS[r]],names)
        with self.assertRaises(ValueError):
            direct.parse('move either one')

    def test_integer_distances(self):
        z = np.zeros((256,256,3),np.uint8)
        w = np.full_like(z,255)
        bank = 2*np.array([direct.feature(z),direct.feature(w)])
        self.assertEqual(direct.route(z,bank),0)
        self.assertEqual(direct.route(w,bank),1)
        self.assertEqual(direct.route(w,bank*0),0)


ARCHIVE = f.ROOT/'artifacts/atlas-instruction-pairs-402.zip'
if __name__ == '__main__':
    ARCHIVE = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
