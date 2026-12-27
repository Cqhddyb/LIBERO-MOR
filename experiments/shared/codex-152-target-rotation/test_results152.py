from copy import deepcopy
import unittest

import card152 as c


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot,cls.rest = c.load()
        cls.card = c.build(cls.pilot,cls.rest)

    def test_actual_fit_floor(self):
        card = self.card
        self.assertEqual(card,c.p.read(c.p.HERE/'card.json'))
        self.assertEqual([a['controls']['first']['requested'] for a in card['fit']],[1,1,0])
        self.assertTrue(all(a['initial']>a['final'] for a in card['fit']))
        self.assertEqual(card['fit_passed'],0)
        self.assertEqual(card['boundary']['stage_contrast'],'insufficient_in_sample_fit')
        self.assertIsNone(card['boundary']['object_zero_shot_sr'])

    def test_no_unreported_substitutions(self):
        self.assertEqual(self.card['new_ticks'],90240)
        self.assertEqual(self.card['replayed'],384)
        for arm in self.card['by_snapshot']:
            self.assertEqual(arm['from_unmodified']['strict']['lost'],37)
            self.assertEqual(arm['from_unmodified']['requested']['lost'],38)
            self.assertEqual(arm['all']['followed'],0)
        self.assertEqual(self.card['rotation']['all']['same_frame']['both_pass']['requested'],0)
        x = deepcopy(self.rest)
        x[2]['rows'][0]['physics'] = c.digest('other')
        self.assertRaises(ValueError,c.build,self.pilot,x)
        self.assertRaises(ValueError,c.build,self.pilot,self.rest[:-1])


if __name__=='__main__':
    unittest.main()
