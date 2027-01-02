from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from test507 import example,seal,w
import audit507
import pilot507 as p


def fixtures():
    out = []
    for mode in p.MODES:
        r = example()['packet']
        r.update(jit=mode,versions=p.ENV)
        if mode=='off':
            r['frames'][1]['qpos'][0]=-0.
            r['frames'][2]['qvel'][3]=1e-14
            r['frames'][2]['eef']=[0.,.003,.004]
            r['frames'][-1]['qvel'][10]=1e-6
        out.append(seal(r))
    return out


class Pilot(unittest.TestCase):
    def test_public(self):
        doc = p.summarize(fixtures(),w)
        audit507.audit(doc)
        self.assertTrue(doc['repeatable'])
        self.assertEqual(doc['pairs']['second']['peak']['eef_mm'],5.)
        for kind in ('denominator','delta','identical','counts','pose','ref','labels','leak'):
            z=deepcopy(doc)
            pair=z['pairs']['first']
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                if kind=='denominator': z['receipts'].pop()
                if kind=='delta': pair['peak']['qpos_max']=.2
                if kind=='identical': pair['handover_exact']=True
                if kind=='counts': pair['stages'][1]['qpos_changed']=0
                if kind=='pose': pair['stages'][4]['target_mm']=1.
                if kind=='ref': pair['references'][0]['tool']=True
                if kind=='labels': z['modes'].reverse();z['modes'][2]='on'
                if kind=='leak': pair['stages'][2]['qpos']=[]
                audit507.audit(z)

    def test_negative(self):
        docs = fixtures()
        with self.assertRaises(ValueError):
            p.summarize(docs[:3],w)
        docs[3]['packet']['frames'][5]['target'][0]=.1
        docs[3]=seal(docs[3]['packet'])
        d=p.summarize(docs,w)
        self.assertFalse(d['repeatable'])
        audit507.audit(d)


if __name__=='__main__':
    unittest.main()
