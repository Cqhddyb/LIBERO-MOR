from copy import deepcopy
import unittest

import card147 as c


class Receipt(unittest.TestCase):
    def test_complete_ledger(self):
        card = c.check()
        self.assertEqual(c.sha(c.encode(card)),'78b754b7c5045056ca2e1e5a26feaeeee028c182f135300fd734b5d82d5d7d57')
        for name,n in [('development',4),('transfer',16)]:
            x = card[name]
            self.assertEqual((x['both_complete']['n'],x['gained'],x['lost']),(n,0,0))
            self.assertEqual(x['compared_deliveries'],n*174)
            for mode in c.MODES:
                self.assertEqual(x[mode]['grants'],x[mode]['returns'])
                self.assertEqual(x[mode]['terminal_reads'],n*6)
                self.assertEqual(x[mode]['ticks'],n*280)
        self.assertRaises(ValueError,c.aggregate,[c.pilot()]*20)

    def test_inconsistent_arms(self):
        for patch in [dict(end='terminal'),dict(grants=29),dict(captures=57),dict(wall_ns=c.LIMIT),
                      dict(delivered=173),dict(ticks=279)]:
            p = c.pilot()
            p['arms'][1].update(patch)
            self.assertRaises(ValueError,c.check_pair,0,p)
        p = c.pilot()
        p['arms'][0]['views'][3] = '1'*64
        self.assertRaises(ValueError,c.check_pair,0,p)
        p = c.pilot()
        p['replay']['arms'][0]['prefix']['commands'] = '1'*64
        self.assertRaises(ValueError,c.check_pair,0,p)

    def test_missing_last_read_is_not_a_timing_pair(self):
        p = deepcopy(c.pilot())
        p['arms'][1].update(end='terminal',delivered=173,wall_ns=c.LIMIT)
        c.check_pair(0,p)
        x = c.summarize([p])
        self.assertEqual((x['lost'],x['cache']['terminal_reads'],x['cache']['physical_end']),(1,5,1))
        self.assertEqual(x['both_complete']['n'],0)
        self.assertIsNone(x['both_complete']['wall']['median_reduction_percent'])


if __name__=='__main__':
    unittest.main()
