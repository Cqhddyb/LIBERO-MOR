from copy import deepcopy
import unittest

import resume188 as res


class Recovery(unittest.TestCase):
    def test_disjoint(self):
        todo = [i for g in res.GROUPS if res.GROUPS[g]==3 for i in res.remaining(g)]
        self.assertEqual(todo,[19,48,49,50,51,80,81,82,83,112,113,114,115])
        self.assertEqual(list(res.PRIOR[3])+todo,res.p.slots(3))
        extra = [i for g in res.GROUPS if res.GROUPS[g]==7 for i in res.remaining(g)]
        self.assertEqual(extra,[65,66,67,96,97,98,99])
        self.assertEqual(list(res.PRIOR[7])+extra,res.p.slots(7))
        for invalid in (False,3,0,7):
            with self.assertRaises(ValueError):
                res.remaining(invalid)

    def test_quarantine_is_not_a_pass(self):
        original = res.read(res.p.HERE/'quarantine18.json')
        res.quarantined(original)
        res.quarantined(res.read(res.p.HERE/'quarantine64.json'))
        with self.assertRaises(ValueError):
            res.check(18,original)
        with self.assertRaises(ValueError):
            res.quarantined(dict(original,exclusive_at_end=True))
        altered = deepcopy(original)
        altered['clock']['full']['wall_s'] = 1.
        with self.assertRaises(ValueError):
            res.quarantined(altered)
