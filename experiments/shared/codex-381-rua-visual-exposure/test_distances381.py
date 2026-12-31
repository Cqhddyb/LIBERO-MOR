from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import distances381 as d


def toy():
    train = [dict(role=k%2,expect=k in (2,3),images=[d.pin([k,j]) for j in (0,1)]) for k in range(6)]
    test = [dict(key=d.pin(10+k),images=[d.pin(0),d.pin(k+1)]) for k in range(3)]
    replies = [dict(pair=row['images'],features=d.pin(row),distances=[
        [1]*6,[3,0,1,3,8,9],[2,5,3,0,6,1]]) for row in test]
    return dict(training=train,test=test),replies


class TestDistances(unittest.TestCase):
    def test_isolated_votes(self):
        p,replies = toy()
        v = d.compute(p,replies)[0]['votes']
        self.assertEqual([r['redirect'] for r in v],[False,False,True,False,False,True])
        self.assertEqual(v[1]['nearest'],[1,3,5])
        for r in v:
            self.assertTrue(all(k%2==r['bank'] for k in r['nearest']))

    def test_future_and_invalid(self):
        p,replies = toy()
        for k,x in ((0,2),(1,-2),(2,True)):
            changed = deepcopy(replies)
            changed[1]['distances'][k][1] = x
            with self.assertRaises(ValueError):
                d.compute(p,changed)
        for missing in (replies[:-1],replies[::-1]):
            with self.assertRaises(ValueError):
                d.compute(p,missing)

    def test_ordered_features(self):
        p,_ = toy()
        fit = dict(features=[d.pin(k) for k in range(6)],pairs=[r['images'] for r in p['training']],bank='a'*64)
        d.bank_check(p,fit)
        with self.assertRaises(ValueError):
            d.bank_check(p,dict(fit,pairs=fit['pairs'][::-1]))

    def test_blind_pipe(self):
        if sys.flags.no_site:
            self.skipTest('isolated NumPy process required')
        with tempfile.TemporaryDirectory() as work,d.child(work) as proc:
            proc.stdin.write(b'\x06\x00'+bytes(12*d.px.SIZE))
            proc.stdin.flush()
            fit = d.receive(proc)
            self.assertEqual(len(fit['features']),6)
            proc.stdin.write(b'Q'+bytes(2*d.px.SIZE))
            proc.stdin.flush()
            r = d.receive(proc)
            self.assertEqual(r['distances'],[[0]*6]*3)
            self.assertEqual(fit['features'][0],r['features'])


if __name__=='__main__':
    unittest.main()
