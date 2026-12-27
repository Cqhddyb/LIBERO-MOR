import unittest

import card167 as card


class Archives(unittest.TestCase):
    def test_published_joins(self):
        z=card.checked()
        for m,n,ok,total in [('2b',12,0,488),('8b',10,5,490)]:
            data=z['models'][m]
            self.assertEqual(data['unique_packets'],total)
            self.assertEqual(sorted(x['group'] for x in data['pairs']),list(range(20)))
            self.assertEqual(data['transfer']['route']['matched'],n)
            self.assertEqual(data['transfer']['appropriate'],card.tree.fraction(ok,n))
            for iface,items in data['transfer']['interfaces'].items():
                for r in items.values():
                    for name,d in [('supplied',16),('route_matched',n),('also_appropriate',ok)]:
                        self.assertEqual(r[name]['both_orders'],card.tree.fraction(0,d))
                        for k in ('direct','delegate'):
                            self.assertEqual(sum(r[name]['by_first'][k]['types'].values()),d)
                    self.assertEqual(r['route_and_all_four']['d'],16)
                    self.assertEqual(r['route_appropriate_and_all_four']['d'],16)
            mixed=data['transfer']['interfaces']['mixed']['button']['route_matched']['by_first']
            self.assertEqual([mixed[k]['types']['both'] for k in ('direct','delegate')],
                             [0,1] if m=='2b' else [0,9])

    def test_public_shortcut(self):
        z=card.fixture()
        self.assertEqual(z['unique_packets'],478)
        self.assertEqual(z['transfer']['appropriate'],card.tree.fraction(16,16))
        self.assertEqual(z['original']['routed']['transfer']['combined']['declaration']['done_if_positive'],
                         card.tree.fraction(0,32))
        self.assertEqual(z['original']['supplied']['transfer']['arms']['missing']['appropriate_both']['n'],0)
