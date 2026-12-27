import unittest

import inventory151 as c


class Eligibility(unittest.TestCase):
    def test_input_candidates_not_scores(self):
        for held in range(3):
            a = c.allocation(held)
            self.assertNotIn(c.DEV[held],a['by_target'])
            self.assertEqual(a['visible_starts'],40)
            self.assertEqual(a['wrist_both'],[40,36,36][held])
            self.assertEqual(a['min_front_pixels'],[86,139,86][held])
        self.assertRaises(ValueError,c.selected,False)
        self.assertRaises(ValueError,c.selected,-1)

    def test_exhaustive_disjoint_roles(self):
        keys = [c.selected(i) for i in range(3)]
        for k in c.KEYS:
            self.assertEqual([j for j in range(3) if k not in keys[j]],[c.corpus.target_id(k)])
        self.assertEqual(len(set.union(*map(set,keys))),120)

    def test_no_pilot_recount(self):
        first = c.read(c.HERE/'pilot.json')
        self.assertRaises(ValueError,c.recount,first,[first]*3)
        self.assertRaises(ValueError,c.recount,first,[first]*2)


if __name__=='__main__':
    unittest.main()
