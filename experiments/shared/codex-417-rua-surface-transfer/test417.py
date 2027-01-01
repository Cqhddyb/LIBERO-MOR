"""No weights, policy workers or simulation. Only published bindings and synthetic failures."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import transfer417 as a
from transfer417 import h,old,surf


def group(letter='k',offset='1'):
    return [dict(pair=letter+offset,side=i,strict=i==0,low_impact=i==0,nominal=True,opposite=False,
                 exposure='unknown',mover='x',reference='ab'[i],surface=letter,right_head=None,touched=True,
                 protected=False,released20=True,ever_lost=False,lost_at_end=False) for i in (0,1)]


class Transfer(unittest.TestCase):
    def test_do_not_fill_missing_surfaces(self):
        x = group()
        card = surf.summarize(x)
        self.assertIsNone(card['every_surface'])
        self.assertIsNone(card['overall']['head'])
        self.assertEqual(list(card['by_exposure']),['unknown'])
        y = group('l')
        y[1]['reference']='c'
        card = surf.summarize(x+y)
        self.assertEqual(card['any_success'],[1,3])
        self.assertEqual(card['every_surface'],[1,1])
        y[0]['strict']=False
        self.assertEqual(surf.summarize(x+y)['every_surface'],[0,1])

    def test_wrong_head_accidental_success_and_no_touch(self):
        x,y = group(),group('l')
        for r in x+y:
            r.update(right_head=True)
        x[0]['right_head']=False
        x[1]['touched']=False
        heads = surf.summarize(x+y)['overall']['head']
        self.assertEqual(heads,dict(right=3,wrong=1,wrong_but_strict=1,right_no_touch=1,
                                    right_touch_failed=1,right_strict=1))

    def test_incomplete_or_mixed(self):
        x = group()
        for bad in ([],x[:1],x+x,[x[0],dict(x[1],mover='z')],[x[0],dict(x[1],right_head=True)]):
            with self.assertRaises(ValueError):
                surf.summarize(bad)
        with self.assertRaises(ValueError):
            surf.combine([dict(actor='a'),dict(actor='b')])

    def test_qualification_and_exposure(self):
        cat = h.catalog(ARCHIVE)
        seen = {tuple(p) for p in a.read(a.HERE/'design.json')['seen']}
        dev = old.select(cat,[d['index'] for d in a.read(a.OLD/'training.json')['development']])
        test = old.select(cat,range(48))
        self.assertEqual(a.check_split(dev,test,seen),a.read(a.HERE/'design.json')['cells'])
        for field in ('seed','screen','requests'):
            edited = deepcopy(test)
            edited[0][field] = dev[0][field]
            with self.assertRaises(ValueError):
                a.check_split(dev,edited,seen)
        with self.assertRaises(ValueError):
            a.check_split(dev,test,set())

    def test_public_readout_does_not_guess_history(self):
        cat = h.catalog(ARCHIVE)
        p = old.plans(cat)['pilot']['hybrid']
        e = json.loads(gzip.decompress((a.OLD/'pilot.json.gz').read_bytes()))['hybrid']
        record = surf.verified(cat,p,h.digest(p),e,h.digest(e))
        card = surf.combine([record])
        self.assertEqual(card['card']['by_exposure']['unknown']['strict'],4)
        self.assertEqual(card['transport']['switch_to_direct'],4)
        self.assertIsNone(card['card']['overall']['head'])
        bad = deepcopy(e)
        bad['ledger']['records'].pop()
        with self.assertRaises(ValueError):
            surf.verified(cat,p,h.digest(p),bad,h.digest(bad))


if __name__=='__main__':
    ARCHIVE=Path(sys.argv.pop(1))
    unittest.main()
