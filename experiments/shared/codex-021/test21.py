import unittest

from score21 import score


class Endpoints(unittest.TestCase):
    def test_basket_only(self):
        result = score([96]*29+[32], [{}]*29+[{'basket_1':1}], 'target')
        self.assertEqual(result['strict_first'],10)
        self.assertTrue(result['relaxed_only'] and result['relaxed20'])
        self.assertFalse(result['strict20'] or result['outside_after_strict'])
        self.assertTrue(result['endpoint_strict_loss'])

    def test_target_and_other(self):
        for name,bits in [('target',34),('other',32)]:
            result = score([bits]*10,[{'basket_1':1,name:2}]*10,'target')
            self.assertFalse(result['strict'] or result['relaxed'])
            self.assertIsNone(result['strict_first'])
            self.assertEqual(result['other_total3'],name=='other')

    def test_short_and_missing(self):
        self.assertIsNone(score([96]*29,[{}]*29,'target')['strict20'])
        with self.assertRaises(AssertionError):
            score([96]*30,[{}]*29,'target')
        with self.assertRaises(AssertionError):
            score([96]*10,[{'target':3}]*10,'target')

    def test_reentry(self):
        result = score([96]*10+[0]+[96]*19,[{}]*30,'target')
        self.assertTrue(result['strict'] and result['outside_after_strict'])
        self.assertFalse(result['inside20'] or result['endpoint_strict_loss'])

    def test_cumulative_not_run(self):
        result = score([0]*10,[{'other':1},{}]*3+[{}]*4,'target')
        self.assertTrue(result['other_total3'])
        self.assertFalse(result['other_run3'])


if __name__ == '__main__':
    unittest.main()
