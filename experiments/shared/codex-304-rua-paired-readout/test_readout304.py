from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_rua_paired_readout import summarize


def block(values):
    return [dict(reset='r',instruction=str(i%2),frames=str(i//2),state='ready' if i in (0,3) else 'wrong_bin',
                 logits=[0.,v],answer='true' if v>0 else 'false' if v<0 else 'INVALID')
            for i,v in enumerate(values)]


class Readout(unittest.TestCase):
    def test_always_hold_with_signal(self):
        x = block([-4,-2,-1,-5])
        report = summarize(x)
        self.assertEqual(report,summarize(x[::-1]))
        self.assertEqual(report['crossed_gap']['median'],6.)
        for k in ('fixed_frames','fixed_instruction'):
            self.assertEqual(report[k]['positive_twice'],1)
            self.assertEqual(report[k]['both_actions_correct'],0)

    def test_opposite_and_ties(self):
        doc = summarize(block([-1,-2,-1,-1]))
        self.assertEqual(doc['fixed_instruction']['delta'],dict(n=2,positive=0,tied=1,negative=1,median=-.5))
        self.assertEqual(doc['crossed_gap']['negative'],1)

    def test_axes(self):
        r = summarize(block([0,1,0,1]))
        self.assertEqual(r['fixed_instruction']['delta']['tied'],2)
        self.assertEqual(r['fixed_frames']['delta']['tied'],0)
        self.assertEqual(r['crossed_gap']['tied'],1)

    def test_unknown_and_same_state(self):
        x = block([1,1,1,1]); x[0]['state']='unconfirmed';x[1]['state']='ready'
        r = summarize(x)
        self.assertEqual(r['fixed_instruction']['unresolved'],1)
        self.assertEqual(r['fixed_instruction']['same_state'],1)
        self.assertEqual(r['fixed_frames']['eligible'],1)
        self.assertIsNone(r['crossed_gap']['median'])

    def test_behavior_only(self):
        x = block([-2,2,2,-2])
        for v in x:
            v['logits'] = None
        r = summarize(x)
        self.assertFalse(r['readout_available'])
        self.assertEqual(r['fixed_instruction']['both_actions_correct'],2)
        self.assertIsNone(r['fixed_frames']['delta'])
        self.assertIsNone(r['crossed_gap'])

    def test_refuse(self):
        x = block([-1,2,1,-1])
        for y in ([],x[:-1],x+x[:1]):
            with self.assertRaises(ValueError):
                summarize(y)
        for k,v in (('logits',None),('logits',[1.,float('nan')]),('logits',[True,0]),('answer','true'),
                    ('state','late'),('frames','other')):
            with self.assertRaises(ValueError):
                summarize([dict(x[0],**{k:v})]+x[1:])
