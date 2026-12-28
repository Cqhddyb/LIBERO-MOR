import unittest

import card196 as c


class SealedControls(unittest.TestCase):
    def test_all_pairs(self):
        d = c.check()
        self.assertEqual(c.sha(c.encode(d)),'5ead442cab7faaecdfa4a5240191544b365b5db2fac55d32447b55a705381593')
        self.assertEqual((d['starts'],d['requests'],d['verified'],d['pending']),(8,11,22,[]))
        x = d['scores']['all']
        self.assertEqual(x['retained'],dict(both=12,only_active=0,only_hold=10,neither=0))
        self.assertEqual(x['continuous'],dict(both=4,only_active=0,only_hold=18,neither=0))
        self.assertEqual((x['hold']['counts']['strict'],x['active']['counts']['strict']),(0,0))
        self.assertEqual((x['active']['lost_with_contact'],x['active']['lost_without_contact']),(9,1))
        for k in c.previous.ORDERS:
            self.assertEqual(d['scores'][k]['retained']['only_hold'],5)

    def test_no_partial_ranking_or_shifted_parent(self):
        parts = c.load()
        missing = parts.pop(3)
        self.assertEqual(c.collect(parts)['pending'],c.p.slots(3))
        parts[3] = missing
        missing[-1]['prefix']['states'] = 'd'*64
        self.assertRaises(ValueError,c.collect,parts)
