from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read382 as r
from read382 import task as t


def fake():
    return {(a,0,h,e,j):'redirect' if (e=='a' and j==0 or e=='b' and j==1) else 'keep'
            for a,h,e,j in product(t.ACCESS,(0,1),t.EVENTS,(0,1))}


class TestSameView(unittest.TestCase):
    def test_pair_logic(self):
        data = fake()
        self.assertEqual(t.score([0],data)['sensor']['both_reaches'],dict(n=1,passed=1))
        for q in data:
            if q[0]=='visual':
                data[q] = 'keep'
        result = t.score([0],data)
        self.assertEqual(result['visual']['questions'],dict(n=12,passed=8))
        self.assertEqual(result['visual']['changed_pairs']['both_keep'],4)
        self.assertEqual(result['visual_to_sensor']['changed_pairs']['gained'],4)
        self.assertEqual(result['visual_to_sensor']['questions']['retained'],8)
        self.assertEqual(result['visual']['static_pairs']['passed'],2)
        self.assertEqual(result['visual']['by_intent']['passed'],0)

    def test_failures(self):
        data = fake()
        data['visual',0,0,'a',0] = None
        data['visual',0,0,'b',1] = 'keep'
        data['visual',0,0,'b',0] = 'redirect'
        data['visual',0,1,'b',0] = 'redirect'
        p = t.score([0],data)['visual']
        self.assertEqual(p['changed_pairs'],dict(reversed=1,invalid=1,both_redirect=1,both_keep=0,both_correct=1))
        self.assertEqual(p['options']['target']['invalid'],1)
        self.assertEqual(p['arm_matches']['passed'],4)
        self.assertEqual(p['arm_differs']['passed'],4)
        self.assertEqual(p['both_intents']['passed'],0)
        data.popitem()
        with self.assertRaises(ValueError):
            t.score([0],data)
        data = fake()
        data[next(iter(data))] = False
        with self.assertRaises(ValueError):
            t.score([0],data)

    def test_blind_visual_bound(self):
        for bits in product(t.TOOLS,repeat=6):
            x = {key:bits[3*key[2]+t.EVENTS.index(key[3])] for key in fake()}
            p = t.score([0],x)['visual']
            self.assertLessEqual(p['questions']['passed'],8)
            self.assertEqual(p['changed_pairs']['both_correct'],0)

    def test_same_bytes_except_user(self):
        items = []
        for a,h,e,j in product(t.ACCESS,(0,1),t.EVENTS,(0,1)):
            sample = dict(index=0,role=h,event=e,images=[r.pin(h),r.pin([h,e])],key=r.pin([0,h,e]))
            items.append(r.ticket(sample,a,j))
            text = r.cue((a,0,h,e,j))
            self.assertEqual(text.split('\n',1)[1],r.cue((a,0,1-h,e,1-j)).split('\n',1)[1])
            if a=='visual':
                self.assertEqual(text,r.cue((a,0,1-h,'sham',j)))
            else:
                self.assertIn('Independent object tracker:',text)
        r.check(items,[0])
        with self.assertRaises(ValueError):
            r.check(items[:-1]+[items[0]],[0])
        items[-1]['images'] = items[0]['images']
        with self.assertRaises(ValueError):
            r.check(items,[0])


if __name__=='__main__':
    unittest.main()
