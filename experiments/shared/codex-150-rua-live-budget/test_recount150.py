import unittest

import card150 as c


class Recount(unittest.TestCase):
    def test_ledger(self):
        card = c.check()
        self.assertEqual(c.sha(c.encode(card)),'c2ffffd8e4929b3e4b7c9cb8b5c0b115c9726c403c22b3f6c4ad619f1c9cdbb9')
        self.assertEqual(card['questions']['calls'],38)
        self.assertEqual(card['questions']['distinct_packets'],20)
        t = card['transfer']
        self.assertEqual(t['paired']['opportunity']['accepted'],dict(cache_only=6,both=2))
        self.assertEqual(t['paired']['same_workload'],6)
        self.assertEqual(t['paired']['decision_differences'],0)
        self.assertEqual(t['paired']['strict_flips'],0)
        self.assertEqual(t['cache']['clock']['accepted_only']['failed_if_positive']['n'],5)
        self.assertEqual(t['repeat']['clock']['strict_without_accepted_answer'],3)
        self.assertEqual(t['repeat']['clock']['physical_unknown'],2)
        self.assertEqual([x['cost']['ticks'] for x in t['rows'] if x['cost']['strict'] is None],[255,260])
        self.assertEqual(sum(t[m]['counts']['returns'] for m in c.r.MODES),436)
        self.assertEqual(sum(t[m]['counts']['direct'] for m in c.r.MODES),80)
        self.assertEqual(sum(t[m]['clock']['totals']['ticks'] for m in c.r.MODES),4435)
        for m in c.r.MODES:
            self.assertEqual(t[m]['selective'],2)
            self.assertEqual(t[m]['counts']['returns'],t[m]['counts']['grants'])


if __name__=='__main__':
    unittest.main()
