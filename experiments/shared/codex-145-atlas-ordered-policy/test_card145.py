import unittest

import card145 as c
from test_run145 import mock


def stable(r,truth):
    _,pair,actions,_,_ = c.r.trial(r['slot'])
    p = r['physical']
    p['events']['truth'] = truth
    p['score'] = c.r.metrics.score(pair,actions,p['events'],horizon=c.r.N)
    r['replay'] = c.sha(c.encode(p))


class Pairs(unittest.TestCase):
    def test_count_exposure_once(self):
        groups = [[mock(i) for i in range(k,k+4)] for k in range(0,48,4)]
        self.assertRaises(ValueError,c.summarize,groups[:-1])
        self.assertRaises(ValueError,c.summarize,groups[::-1])
        card = c.summarize(groups)
        self.assertEqual((card['episodes'],card['distinct_operations']),(48,32))
        self.assertEqual((card['single']['n'],card['dual']['n']),(24,24))
        self.assertEqual((card['clocks']['ticks'],card['clocks']['calls']),(26880,2256))
        self.assertIsNone(card['both_singles_retained']['ordered_successes'])

    def test_missing_single_prevents_attribution_not_scoring(self):
        rows = [mock(i) for i in range(4)]
        stable(rows[0],'1'*560)
        for row in rows[2:]:
            stable(row,'1'*5+'3'*555)
        card = c.summarize([rows],pilot=True)
        self.assertEqual((card['dual']['terminal'],card['dual']['requested_sequence']),(2,1))
        self.assertEqual(card['order']['reversed'],1)
        self.assertIsNone(card['both_singles_retained']['ordered_successes'])
        stable(rows[1],'2'*560)
        card = c.summarize([rows],pilot=True)
        self.assertEqual(card['both_singles_retained'],dict(groups=1,eligible_orders=2,ordered_successes=1))


if __name__=='__main__':
    unittest.main()
