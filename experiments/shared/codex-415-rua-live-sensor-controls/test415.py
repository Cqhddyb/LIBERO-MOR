"""Paired, counterfactual sensor checks. Synthetic observations only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import sensors415 as s


def make(side,c):
    def label(ok):
        return dict(strict=ok,low_impact=ok,opposite=False,ever_lost=False,lost_at_end=False,protected=False)
    ob = dict(packets=['0'*64,s.digest([side,c])],images=['a'*64]*3,dx_um=40030 if c=='clean' else -175)
    return dict(pair='400-52',side=side,condition=c,keep=label(c=='clean'),retry=label(side==0 and c=='stall'),
                observation=ob)


def fixture():
    subs,answers = [],{}
    for i in (0,1):
        for c in ('clean','stall'):
            m = {mode:s.digest([i,c,mode]) for mode in s.MODES}
            subs.append(dict(row=make(i,c),prior=c=='stall',stalled=i==0,mapping=m))
            answers[m['gray']] = (c=='stall')==(i==0)
            answers[m['missing']] = i==1
            answers[m['crossed']] = not answers[m['gray']]
    return subs,answers


class Sensors(unittest.TestCase):
    def test_one_factor(self):
        p,q = [s.a.question(make(0,c)) for c in ('clean','stall')]
        g,m,x = [s.variant(p,q,mode) for mode in s.MODES]
        self.assertEqual(g['text'],p['text'])
        self.assertEqual(g['images'],s.BLACKOUT)
        self.assertEqual(m['text'].replace('unavailable','40.030 mm'),p['text'])
        self.assertEqual(x['text'],q['text'])
        self.assertIn('0.175 mm',x['text'])
        self.assertEqual(m['images'],p['observation']['images'])
        self.assertEqual(m['images'],x['images'])
        self.assertEqual(s.packet(g,{}).split(b'\n',1)[1],s.GRAY*3)
        with self.assertRaises(ValueError):
            s.variant(p,s.a.question(make(1,'stall')),'crossed')

    def test_duplicates(self):
        p,q = [s.a.question(make(0,c)) for c in ('clean','stall')]
        g,m,x = [s.variant(p,q,mode) for mode in s.MODES]
        self.assertEqual(len(s.group([m,x,g,dict(g)])),3)
        for wrong in ([g,dict(g,text='other')],[m,m],[x,x]):
            with self.assertRaises(ValueError):
                s.group(wrong)

    def test_counterfactual_changes(self):
        r = s.compare(*fixture())
        self.assertEqual(r['follow_swapped'],4)
        for mode,(correct,paired,changed) in {'live':(4,2,0),'gray':(4,2,0),'missing':(2,0,2),'crossed':(0,0,4)}.items():
            item = r['modes'][mode]
            self.assertEqual((item['correct'],item['paired'],item['changed']),(correct,paired,changed))
        self.assertEqual(r['modes']['crossed']['physical']['clean']['damage'],[2,2])
        self.assertEqual(r['modes']['gray']['physical']['stall']['rescue'],[1,1])

    def test_no_partial_scores(self):
        subs,ans = fixture()
        key = next(iter(ans))
        for invalid in (dict(ans,extra=True),dict(ans,**{key:1}),{k:v for k,v in ans.items() if k!=key}):
            with self.assertRaises(ValueError):
                s.compare(subs,invalid)
        with self.assertRaises(ValueError):
            s.compare(subs+[deepcopy(subs[0])],ans)


if __name__=='__main__':
    unittest.main()
