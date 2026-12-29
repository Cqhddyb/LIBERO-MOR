"""No real logits or labels. Includes the no-decision case."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from seal253 import paired,large,digest
import vla_diag_rua_binding_card as c
sys.path.insert(0,str(large.e.PAST))
from test_transfer250 import example


class Card(unittest.TestCase):
    def setUp(self):
        self.options = [(True,False),(False,True),(True,True),(False,False)]

    def test_no_choice(self):
        out = c.summary(self.options,[None]*4,[True,False]*2)
        self.assertEqual(out['strict'],dict(yes=0,n=0,rate=None))
        self.assertEqual((out['lower'],out['upper']),(1,3))
        self.assertEqual(out['abstained_identical'],out['abstained_distinct'])
        self.assertEqual(out['only_left']['available'],1)
        self.assertIsNone(out['only_right']['hit']['rate'])

    def test_one_winner(self):
        out = c.summary(self.options,[0,1,0,None],[False]*4)
        self.assertEqual(out['only_left']['hit']['rate'],1.)
        self.assertEqual(out['only_right']['hit']['rate'],1.)
        self.assertEqual(out['vs_always_right'],1)
        self.assertEqual(out['lower'],out['upper'])
        self.assertEqual(out['strict']['yes'],3)

    def test_overlap(self):
        out = c.compare(self.options,[None,1,0,None],[1,0,None,None])
        self.assertEqual(out,dict(common=1,old_only=1,new_only=1,neither_chose=1,switched=1,
                                  gain=0,loss=1,both_pass=0,both_fail=0))
        with self.assertRaises(ValueError):
            c.compare(self.options,[None,True,0,1],[1]*4)

    def test_two_workers(self):
        p,ledger = example()
        source = {k:ledger['outcomes'][k]['strict'] for k in large.api.transfer.source_keys(p['routes'][0],0)}
        m,texts = large.api.schedule(p,digest(p),source)
        def make(name):
            worker = digest(name)
            e = dict(schema=paired.single.SCHEMA,worker=worker,schedule=digest(m),
                     calls=[dict(question=q,logits=[1.,-1.],local_ns=10,wait_ns=20) for q in texts])
            a = paired.single.freeze(m,digest(m),worker,e)
            b = paired.freeze(m,digest(m),worker,e)
            return worker,e,a,digest(a),b,digest(b)
        old,new = make('a'),make('b')
        def run():
            return c.score(p,digest(p),m,digest(m),ledger,digest(ledger),old,new)
        out = run()
        self.assertEqual(out['new_vs_old']['matched']['dual']['neither_chose'],12)
        old[4]['rows'][0]['matched']['choice'] = 1
        with self.assertRaises(ValueError):
            run()


if __name__=='__main__':
    unittest.main()
