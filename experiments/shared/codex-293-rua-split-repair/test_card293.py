import unittest
from copy import deepcopy
import audit293 as a
from recount293 import independent


class PilotRecount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = a.checked('pilot',a.PILOT)

    def test_separate_transport(self):
        rep = a.report('pilot',a.PILOT)
        self.assertEqual((rep['starts'],rep['physical'],rep['intent_references']),(4,32,16))
        self.assertEqual(sum(d['n'] for d in rep['state'].values()),16)
        group = rep['state']['wrong_bin']
        self.assertEqual([group['arms'][k]['strict'] for k in a.card.ARMS],[0,0,3,6])
        self.assertEqual(group['arms']['both']['witnessed'],3)
        self.assertEqual(group['paired']['strict']['reroute_b_to_both']['gain'],6)
        self.assertEqual(rep['state']['ready']['paired']['strict']['keep_to_both']['loss'],6)

    def test_second_checker(self):
        tab = a.card.grid(self.rows)
        independent(self.rows,tab)
        q = next(iter(tab.values()))['keep']
        q['witnessed'] = not q['witnessed']
        self.assertRaises(ValueError,independent,self.rows,tab)

    def test_missing_and_duplicate(self):
        self.assertRaises(ValueError,a.card.grid,self.rows[:-1])
        self.assertRaises(ValueError,a.card.grid,self.rows[:4]*2)
        self.assertRaises(ValueError,a.checked,'pilot','1'*64)

    def test_grasp_does_not_license_arbitrary_carry_time(self):
        d = deepcopy(self.rows[3]['physical'])
        d['events'][1][-1] = 280
        self.assertRaises(ValueError,a.card.adjudicate,'ar-bp',a.card.names(self.rows[3]['ticket']['scene']),
                          'both',d['streams'],d['events'],d['modes'])

    def test_support_is_not_enough(self):
        row = self.rows[3]
        d = deepcopy(row['physical'])
        names = a.card.names(row['ticket']['scene'])
        def score():
            return a.card.adjudicate('ar-bp',names,'both',d['streams'],d['events'],d['modes'])
        self.assertTrue(score()['witnessed'])
        atom = d['streams']['atoms']
        atom['ap'] = atom['ap'][:-1]+'1'
        self.assertTrue(score()['strict'])
        self.assertFalse(score()['witnessed'])


if __name__=='__main__':
    unittest.main()
