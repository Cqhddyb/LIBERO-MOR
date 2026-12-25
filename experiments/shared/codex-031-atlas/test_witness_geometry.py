import unittest
from collections import Counter
import numpy as np
import witness_geometry as g


class Cases(unittest.TestCase):
    def test_coverage(self):
        _, jobs = g.roster()
        panel = [g.bank.SCENES[j['scene']] for j in jobs if g.pilot(j)]
        self.assertEqual(Counter(s.arena for s in panel),dict.fromkeys(g.bank.ARENAS,5))
        self.assertEqual(Counter(o for s in panel for o in (s.a,s.b)),dict.fromkeys(g.bank.TARGETS,4))
        self.assertEqual(len({j['end'] for j in jobs}),180)

    def test_extents(self):
        p = g.SIGNS * [.04,.03,.02] + [.21,.08,.8]
        centre, dims = g.bounds(p)
        np.testing.assert_allclose(centre,[.21,.08,.8]); np.testing.assert_allclose(dims,[.08,.06,.04])
        with self.assertRaises(ValueError):g.bounds(p*0)
        p[0,0] = np.nan
        with self.assertRaises(ValueError):g.bounds(p)


if __name__ == '__main__': unittest.main()
