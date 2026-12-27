import unittest

import bank163 as b


def fixture(g):
    rows=[]
    for i,action in zip(b.indices(g),b.ACTIONS,strict=True):
        window = [dict(tick=t,target_mask=3 if action=='delegate' else 0,other_finger=False,
                       grip=1 if action=='delegate' else -1,delta_z=.020) for t in range(271,281)]
        rows.append(dict(index=i,proof=b.reference(i),window=window))
    return dict(label=b.label(g),rows=rows)


class Physical(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(len({i for g in range(20) for i in b.indices(g)}),40)
        for idx in (-1,True,0,1,80):
            with self.assertRaises(ValueError):
                b.source(idx)

    def test_split(self):
        q=b.recount([fixture(g) for g in range(20)])
        self.assertEqual((q['dev']['eligible'],q['transfer']['eligible']),(4,16))
        self.assertEqual(q['transfer']['fixed']['direct']['both'],0)
        self.assertEqual(q['transfer']['fixed']['delegate']['retain'],16)

    def test_one_bad_tick_is_not_replaced(self):
        for key,val in [('delta_z',.019999),('other_finger',True),('target_mask',1)]:
            doc=fixture(0);doc['rows'][0]['window'][3][key]=val
            self.assertFalse(b.judge(0,doc)['eligible'])

    def test_malformed_window(self):
        for key,val in [('delta_z',float('nan')),('tick',280),('grip',-1),('target_mask',True)]:
            doc=fixture(0);doc['rows'][0]['window'][0][key]=val
            with self.assertRaises(ValueError):
                b.judge(0,doc)

    def test_wrong_motion(self):
        for k in ('prefix','asked240','opening','states','commands','target_mask','process','strict'):
            doc=fixture(1);doc['rows'][1]['proof'][k]=None
            with self.assertRaises(ValueError):
                b.judge(1,doc)

    def test_swaps(self):
        doc=fixture(1)
        with self.assertRaises(ValueError):
            b.judge(0,doc)
        doc['rows'].reverse()
        with self.assertRaises(ValueError):
            b.judge(1,doc)

    def test_receipts(self):
        from card163 import archived
        result=archived()
        self.assertEqual(result['transfer']['eligible'],16)
        self.assertEqual(result['dev']['eligible'],4)
        self.assertEqual(result['new_policy_trials'],0)
