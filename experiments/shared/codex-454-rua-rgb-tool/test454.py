import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from score454 import a, score, identity, PLAN, pin, external
from audit454 import rgb


class Calibration(unittest.TestCase):
    def test_cache_and_rounding(self):
        dark,bright = bytes(rgb.SIZE),bytes([255])*rgb.SIZE
        tool = rgb.Readings()
        self.assertEqual(tool.get(dark,bright),255000)
        self.assertEqual(tool.get(dark,bright),255000)
        self.assertEqual(tool.get(dark,dark),0)
        self.assertEqual((tool.requests,len(tool.values)),(3,2))
        self.assertRaises(ValueError,tool.get,dark,b'')
        # 12288 / 196608 * 1000 is exactly 62.5.
        self.assertEqual(rgb.measure(dark,b'\x01'*12288+dark[12288:]),63)

    def test_fit(self):
        self.assertEqual(rgb.fit([8,10],[2,4])['cut'],6)
        self.assertFalse(rgb.raised(6,6))
        self.assertTrue(rgb.raised(7,6))
        for hi,lo in (([1],[0]),([1,2],[2,3]),([2,2],[2,2]),([True,1],[0,0])):
            self.assertRaises(ValueError,rgb.fit,hi,lo)


class Development(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = a.verify()
        cls.plan,cls.metrics,cls.rows,cls.jobs,_ = cls.data

    def test_separation(self):
        self.assertEqual(pin(self.plan),PLAN)
        self.assertEqual(len(self.jobs),128)
        self.assertEqual((self.metrics['reads'],self.metrics['computed']),(64,32))
        for room,fold in self.plan['folds'].items():
            self.assertNotIn(room,fold['sources'])
            self.assertEqual((len(fold['sources']),fold['n']),(3,24))
        rows = copy.deepcopy(self.rows)
        rows[0]['images'][:2] = rows[-1]['images'][:2]
        self.assertRaises(ValueError,a.derive,rows,self.metrics)
        self.assertRaises(ValueError,a.derive,self.rows[:-1],self.metrics)
        self.assertRaises(ValueError,a.derive,self.rows,dict(self.metrics,computed=64))

    def test_readout_only(self):
        ordered = a.questions(self.rows)
        for r in self.rows:
            for _ in 'HL':
                x,y = ordered[:2]
                ordered = ordered[2:]
                self.assertEqual(x['images'],y['images'])
                self.assertEqual(x['text'].replace('reading = '+str(r['readings']['aligned'])+'.',
                                                   'reading = '+str(r['readings']['swapped'])+'.'),y['text'])
        bad = copy.deepcopy(self.rows)
        bad[1]['readings']['swapped'] = bad[1]['readings']['aligned']
        self.assertRaises(ValueError,a.questions,bad)

    def test_follow_and_outcome(self):
        it = iter(a.questions(self.rows))
        values = {next(it)['header']:r['hold'][m]==(claim=='H') for r in self.rows for claim in 'HL' for m in a.ARMS}
        s = score(self.rows,values)['summary']
        self.assertEqual(s['opposite_advice'],dict(n=60,flips=60,follow_both=60,oppose_both=0))
        self.assertIsNone(s['same_advice']['follow_both'])
        self.assertEqual(s['arms']['aligned']['robust_requests'],15)
        self.assertEqual(s['arms']['aligned']['strict_lookup'],62)
        self.assertEqual(s['arms']['swapped']['correct'],2)
        self.assertEqual(s['arms']['unaided']['correct'],31)
        self.assertEqual(s['swap_reading']['lost'],60)
        self.assertEqual(s['swap_reading']['gained'],0)

    def test_fixed_response_and_binding(self):
        values = {j['header']:True for j in self.jobs}
        actor = identity(self.plan)
        ledger = dict(actor=actor,plan=PLAN,answers=values)
        result = external(self.data,ledger,actor,pin(ledger))
        self.assertEqual(result['summary']['arms']['aligned']['robust_requests'],0)
        self.assertEqual(result['summary']['arms']['aligned']['wording_action_flips'],32)
        self.assertEqual(result['summary']['opposite_advice']['follow_both'],0)
        foreign = dict(ledger,actor='1'*64)
        self.assertIsNone(external(self.data,foreign,foreign['actor'],pin(foreign))['summary']['add_tool'])
        self.assertRaises(ValueError,external,self.data,ledger,'0'*64,pin(ledger))
        self.assertRaises(ValueError,external,self.data,ledger,actor,'0'*64)
        values[self.jobs[0]['header']] = 1
        self.assertRaises(ValueError,score,self.rows,values)
        values.pop(self.jobs[0]['header'])
        self.assertRaises(ValueError,score,self.rows,values)


if __name__=='__main__':
    unittest.main()
