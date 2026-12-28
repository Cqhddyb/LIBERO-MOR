import unittest

import plan192 as p
import rebuild192 as r


class Pairs(unittest.TestCase):
    def test_population(self):
        d,pin = p.locked()
        self.assertEqual(pin,'191412d4f37f7bc1af2547afde8da93277b742f76e2861685d07be8628f4675e')
        self.assertEqual(sum(d['tbd_by_molmo'].values()),272)
        self.assertEqual(sum(j['eligible'] for j in d['strata'].values()),55)
        self.assertEqual(len(d['pairs']),24)
        self.assertEqual(sum(j['matched_origin'] for j in d['pairs']),16)
        self.assertEqual(len({p.task(i)[2]['key'] for i in range(48)}),48)

    def test_one_winner_per_pair(self):
        for i in range(0,48,2):
            a,b = p.task(i),p.task(i+1)
            self.assertEqual(a[:2],b[:2])
            self.assertEqual({x[2]['label'] for x in (a,b)},{'positive','negative'})
            self.assertNotEqual(a[2]['end'],b[2]['end'])

    def test_contact_not_enough_and_transient_not_negative(self):
        def label(code,first,strict):
            return p.verdict('ap',dict(endpoint=dict(window=[code]),process=dict(terminal=dict(
                              strict_first=first,strict=strict))))
        self.assertEqual(label('1'*10,19,True),'other')
        self.assertEqual(label('3'*10,19,True),'positive')
        self.assertEqual(label('0'*10,132,False),'other')
        self.assertEqual(label('02'*5,None,False),'negative')
        self.assertEqual(label('1'+'0'*9,None,False),'other')

    def test_foreign_handback(self):
        d = dict(ticket=r.reservation(0),rgb=['a'*64,'b'*64],end=p.task(0)[2]['end'],exclusive_at_end=True)
        r.verify(0,d)
        self.assertRaises(ValueError,r.verify,1,d)
        self.assertRaises(ValueError,r.verify,0,dict(d,exclusive_at_end=False))
        self.assertRaises(ValueError,r.images,bytes(256*256*3*2),d)
