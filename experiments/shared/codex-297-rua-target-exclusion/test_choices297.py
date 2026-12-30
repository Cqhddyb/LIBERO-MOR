import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import choices297 as c
from choices297 import worker as w


def pkt(word,x):
    return w.packet('put the '+word+' in the wooden tray',w.PIXELS.pack(*([float(x)]*9216)))


class TestSelector(unittest.TestCase):
    def setUp(self):
        self.examples = [dict(pkt('a',1),side='negative'),dict(pkt('b',3),side='positive')]
        self.vals,self.memory = w.fit(self.examples)

    def test_known_prefers_matching(self):
        d = w.decide(self.memory,self.vals,pkt('b',1))
        self.assertTrue(d['known'])
        self.assertEqual((d['nearest'],d['exclude'],d['copy']),(1,'positive','positive'))

    def test_unknown_has_no_word_discrimination(self):
        for name in ('c','d'):
            d = w.decide(self.memory,self.vals,pkt(name,2))
            self.assertFalse(d['known'])
            self.assertEqual((d['nearest'],d['copy'],d['exclude']),(0,'negative','positive'))

    def test_no_side_channel(self):
        for x in (dict(pkt('b',1),side='positive'),dict(pkt('a',1),identity='a'),
                  pkt('b',float('nan')),pkt('a',-1),dict(pkt('a',1),depth='')):
            with self.assertRaises(ValueError):
                w.decide(self.memory,self.vals,x)
        with self.assertRaises(ValueError):
            w.fit(self.examples*2)

    def test_isolated(self):
        self.assertEqual(c.invocation(dict(examples=self.examples)),self.memory)
        q = pkt('d',3)
        self.assertEqual(c.invocation(dict(examples=self.examples,question=q)),w.decide(self.memory,self.vals,q))

    def test_committed_sample_order(self):
        rows = c.read(c.HERE/'train-views.json')
        a,b = [c.table(arm,rows) for arm in 'XY']
        self.assertNotEqual(a['weights'],b['weights'])
        for x,y in zip(a['samples'],b['samples'],strict=True):
            self.assertEqual(x[1],y[1])
            self.assertNotEqual(x[2],y[2])
        with self.assertRaises(ValueError):
            c.table('X',rows[::-1])


if __name__=='__main__':
    unittest.main()
