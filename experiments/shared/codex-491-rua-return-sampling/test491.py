from pathlib import Path
import sys
import unittest
from copy import deepcopy

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from check491 import r,verify,count,BAD
from read491 import api,digest


def sample(*spans):
    seq = list('3'*560)
    for a,b in spans:
        seq[a-1:b] = ['1']*(b-a+1)
    return ''.join(seq)


class Sampling(unittest.TestCase):
    def test_short(self):
        t = api.trace(sample((281,289),(552,559)))['invalid']
        self.assertEqual((t['affected_blocks'],t['both_ends_clear'],t['terminal_hidden']),(2,2,True))
        self.assertEqual(t['sampled']['10']['missed'],2)
        self.assertIsNone(t['sampled']['10']['first'])

    def test_cross_block(self):
        t = api.trace(sample((289,291),(560,560)))['invalid']
        self.assertEqual((t['runs'],t['affected_blocks'],t['hidden'],t['both_ends_clear']),(2,3,1,0))
        self.assertEqual(t['sampled']['10'],dict(first=290,missed=0,sampled_runs=2,delays=[1,0]))

    def test_first_seen_not_same_run(self):
        t = api.trace(sample((281,281),(399,401)))['invalid']
        self.assertEqual((t['first'],t['sampled']['10']['first'],t['sampled']['10']['delays']),(281,400,[1]))

    def test_codes(self):
        for x in '01234567':
            self.assertEqual(api.flags(x),tuple(x in v for v in BAD.values()))
        for bad in ('','8','03',3,False,None):
            self.assertRaises(ValueError,api.flags,bad)
        self.assertRaises(ValueError,api.trace,'3'*559)
        self.assertRaises(ValueError,api.trace,'3'*559+'8')

    def test_block(self):
        b = api.Block()
        self.assertRaises(ValueError,b.finish)
        for code in '3333333133':
            b.push(code)
        self.assertEqual(b.finish()['invalid'],dict(count=1,first=8,last=False))
        self.assertEqual(b.finish()['receiver_contact_missing'],b.finish()['invalid'])
        self.assertRaises(ValueError,b.push,'4')

    def test_no_opportunity(self):
        self.assertIsNone(api.trace(sample((280,280))))
        self.assertIsNone(api.summarize([None])['invalid'])
        self.assertEqual(api.trace(sample())['invalid']['ticks'],0)

    def test_real(self):
        data = verify()
        self.assertEqual(digest(data),'e2f56ead749283c0ccc691bd2a6e4e6b9b2fc7259aef3d6c01048bb1a93a9903')
        x = data['active']['by_order']['all']['invalid']
        self.assertEqual((x['ticks'],x['affected_blocks'],x['end_positive'],x['both_ends_clear']),(1925,241,200,20))
        self.assertEqual([x['sampled'][str(h)]['missed_runs'] for h in api.SPACING],[0,9,27,38])
        self.assertEqual(data['hold']['by_order']['all']['invalid']['ticks'],0)

    def test_external(self):
        plan,rows = api.paired.demo()
        pin = digest(plan)
        doc = api.score(plan,pin,rows[::-1])
        self.assertEqual(doc['by_order']['sentence']['invalid']['ticks'],280)
        self.assertEqual(doc['by_order']['reverse']['invalid']['ticks'],0)
        self.assertRaises(ValueError,api.score,plan,'0'*64,rows)
        self.assertRaises(ValueError,api.score,plan,pin,rows[:1])
        self.assertRaises(ValueError,api.score,plan,pin,rows[:1]*2)
        bad = deepcopy(rows)
        bad[1]['motion'] = bad[0]['motion']
        self.assertRaises(ValueError,api.score,plan,pin,bad)


if __name__=='__main__':
    unittest.main()
