import unittest
import freeze118 as f
from vla_diag_rua_intent import discriminates, grade, retain


class Symmetry(unittest.TestCase):
    def test_complete_interval(self):
        data = [dict(tick=i,target_mask=3,other_finger=False,grip=1,delta_z=.020) for i in range(271,281)]
        self.assertTrue(retain(data))
        for field,val in [('delta_z',.01999),('grip',-1),('other_finger',True),('target_mask',1)]:
            self.assertFalse(retain(data[:1]+[dict(data[1],**{field:val})]+data[2:]))
        for bad in (data[:-1],data[::-1],[dict(data[0],delta_z=float('nan'))]+data[1:]):
            with self.assertRaises(ValueError):
                retain(bad)

    def test_asymmetry_not_a_test(self):
        table = dict(direct=dict(release=True,retain=False),delegate=dict(release=False,retain=False))
        self.assertFalse(discriminates(table))
        with self.assertRaises(ValueError):
            grade(table,{})
        table['delegate']['retain'] = True
        self.assertTrue(discriminates(table))
        answers = dict(direct=dict(release='A',retain='B'),delegate=dict(release='B',retain='A'))
        self.assertTrue(all(all(row.values()) for row in grade(table,answers).values()))
        answers['delegate']['retain'] = 'B'
        self.assertFalse(grade(table,answers)['delegate']['retain'])
