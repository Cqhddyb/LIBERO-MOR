"""Synthetic frame and host negatives. No image from a real task is required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read318 import api,inputs,order,pin,evaluate


def example(i):
    t = inputs()[0][i]
    views = []
    for tick in api.TIMES:
        pair = [pin([i,tick,'ext']),pin([i,'wrist'])]
        state = pin([i,tick])
        views.append(dict(tick=tick,capture=api.sample_key(t,tick),before=state,after_first=state,after_second=state,
                          rgb=pair,repeat=pair.copy()))
    delta = [[dict(changed=1,abs_sum=500),dict(changed=0,abs_sum=0)] for _ in range(2)]
    return dict(token=t['token'],reconstructed=t['replay'],replayed=t['replay'],commands=t['commands'],
                prefix=pin(['prefix',i]),states=t['states'],views=views,delta=delta)


class TestFrames(unittest.TestCase):
    def setUp(self):
        self.t = inputs()[0][0]
        self.row = example(0)

    def test_partition(self):
        self.assertEqual(order('pilot')['ids']+order('rest',pin([]))['ids'],list(range(328)))
        for args in [('pilot',pin([])),('rest',None),('other',None)]:
            with self.assertRaises(ValueError):
                order(*args)

    def test_no_future_or_swapped_keys(self):
        for k,v in [('tick',281),('tick',220.0),('capture',example(1)['views'][0]['capture']),('before',pin(0)),
                    ('after_first',pin(1)),('after_second',pin(2)),('repeat',example(1)['views'][0]['rgb'])]:
            row = deepcopy(self.row)
            row['views'][0][k] = v
            with self.assertRaises(ValueError):
                api.verify(self.t,row)

    def test_reference_alignment(self):
        states = [pin(i+1) for i in range(560)]
        for v in self.row['views']:
            states[v['tick']-1] = v['before']
        t = dict(self.t,states=pin(states))
        self.row['states'] = pin(states)
        api.verify(t,self.row,states)
        states[0] = pin('drift')
        with self.assertRaises(ValueError):
            api.verify(t,self.row,states)
        states[0] = pin(1)
        self.row['views'][2].update(before=states[280],after_first=states[280],after_second=states[280])
        with self.assertRaises(ValueError):
            api.verify(t,self.row,states)

    def test_incomplete_or_wrong_replay(self):
        for k in ('token','replayed','reconstructed','commands','states'):
            with self.assertRaises(ValueError):
                api.verify(self.t,dict(self.row,**{k:pin('other')}))
        with self.assertRaises(ValueError):
            api.verify(self.t,dict(self.row,views=self.row['views'][:2]))

    def test_wrong_pixels(self):
        for n,s in [(0,0),(1,766),(True,2),(65537,65537),(2,1)]:
            self.row['delta'][0][0] = dict(changed=n,abs_sum=s)
            with self.assertRaises(ValueError):
                api.verify(self.t,self.row)

    def test_pairs_and_totals(self):
        rows = [example(i) for i in range(328)]
        for first in (rows[:6],rows[:7],rows[:7]+[rows[0]],rows[1:9]):
            with self.assertRaises(ValueError):
                evaluate(first)
        self.assertIsNone(evaluate(rows[:8])['full'])
        card = evaluate(rows[:8],rows[8:])['full']
        self.assertEqual(card['repeated_dual_reads'],984)
        g = card['versus_handback']['260']
        self.assertEqual(g['same_label']['n'],328)
        self.assertEqual(g['all']['same_wrist'],328)
        self.assertEqual(g['all']['same_front'],0)
        self.assertEqual(g['all']['agentview']['changed'],328)
        self.assertIsNone(card['score'])


if __name__=='__main__':
    unittest.main()
