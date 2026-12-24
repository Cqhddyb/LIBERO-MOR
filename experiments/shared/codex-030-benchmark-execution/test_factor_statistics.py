"""Small deterministic controls, not result fixtures."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import factor_statistics as fs


def row(first,strict=False):
    return [first,strict,False,False,None,False,False,first!='none',False,False,False,False,False]


class Statistics(unittest.TestCase):
    def test_published_training_receipts(self):
        out = fs.fit_receipts(fs.HERE/'factor_training.json')
        self.assertEqual(out['distinct_snapshots'],24)
        self.assertFalse(out['closed_loop_assessed'])
        self.assertEqual([r['runs'] for r in out['fixed_control_loss'].values()],[12,12])
        with self.assertRaises(ValueError):
            fs.fit_receipts(fs.HERE/'factor_gate.json')

    def test_primary_counts_not_conditioned_on_grasp(self):
        key = ('A1D0',60702,1200)
        rows = [row(letter if init < 40 else ('none' if letter=='A' else 'A'),letter=='A')
                for _,init,_,letter in fs.dev_keys(key[0])]
        cells,report = fs.parse(dict(dev=rows,clean=[False]*20),key,{key:(.3,.2)})
        split = report['validation']['swapped']['all']
        self.assertEqual(split['first'],dict(requested=0,partner=30,other=0,none=30))
        self.assertEqual(split['strict_by_first']['none'],30)
        self.assertTrue(report['controls']['D0']['fit_ok'])
        self.assertEqual(cells['swapped_requested'].sum(),0)
        self.assertEqual(cells['original_strict'].mean(),.5)
        self.assertEqual(cells['clean_strict'].shape,(4,5))
        _,no_loss_drop = fs.parse(dict(dev=rows,clean=[False]*20),key,{key:(.2,.2)})
        self.assertFalse(no_loss_drop['controls']['D0']['fit_ok'])
        with self.assertRaises(ValueError):
            fs.parse(dict(dev=rows[:-1],clean=[False]*20),key,{key:(.3,.2)})

    def test_zero_reuses_union(self):
        key = ('A0',0,0)
        rows = [row(k[-1]) for k in fs.dev_keys('A0')]
        _,report = fs.parse(dict(dev=rows,clean=[True]*20),key,{})
        self.assertEqual(len(rows)-120,18)
        for d in ('D0','D1'):
            self.assertEqual(report['controls'][d]['first']['requested'],12)
            self.assertNotIn('fit_ok',report['controls'][d])

    def test_inconsistent_events(self):
        for k,v in [('followed',True),('strict20',False),('lift',True),('regrasp',True),('first','A'),('strict',1)]:
            x = row('none')
            x[fs.DEV_FIELDS.index(k)] = v
            with self.assertRaises(ValueError):
                fs.decode((0,40,'original','A'),x)

    def test_same_draws_between_treatments_doses_and_suites(self):
        dev,clean = fs.resampling(120)
        self.assertTrue(np.array_equal(dev,fs.resampling(120)[0]))
        for a,n in ((dev,90),(clean,60)):
            self.assertTrue((a.sum(1)==n).all())
        d = dev.reshape(-1,3,3,10).sum(-1)
        c = clean.reshape(-1,3,4,5).sum(-1)
        self.assertTrue((d == d[:,:,:1]).all())
        self.assertTrue((d[:,:,:1] == 2*c).all())
        ref = np.arange(90).reshape(3,3,10)%2
        self.assertEqual(fs.point(ref-ref,dev)['ci95'],[0,0])

    def test_factorial_sign_and_identification_boundary(self):
        arrays, fits = {},{}
        for a,s,t in fs.run_keys():
            # Only A1D1 responds. Before training A1 already differs from A0.
            x = (1 if a=='A1D1' or a=='A1' else 0)
            arrays[a,s,t] = dict(swapped_requested=np.full((3,10),x,dtype=float))
            fits[a,s,t] = True
        out = fs.effects(arrays,fits,n=64)['swapped_requested']
        self.assertEqual(out['zero_A1_minus_A0']['delta'],1.)
        results = out['contrasts']
        self.assertEqual(results['interaction']['1200']['delta'],1.)
        self.assertEqual(results['interaction']['gate']['response'],'positive')
        self.assertEqual(results['coverage_average']['450']['delta'],.5)
        self.assertEqual(results['path_given_D0']['gate']['response'],'not_identified')
        self.assertEqual(results['coverage_given_A1']['1200_minus_450']['ci95'],[0,0])
        fits['A0D0',60701,450] = False
        checks = fs.effects(arrays,fits,n=64)['swapped_requested']['contrasts']
        self.assertEqual(checks['interaction']['gate']['response'],'not_identified')
        self.assertEqual(checks['coverage_given_A1']['gate']['response'],'positive')

    def test_zero_in_interval_or_one_seed_disagrees(self):
        hi = dict(delta=-.2,seed=[-.1,-.2,-.3],ci95=[-.4,-.05])
        self.assertEqual(fs.gate(hi,hi,[True])['response'],'negative')
        for v in (dict(hi,ci95=[-.4,0]),dict(hi,seed=[-.2,.1,-.5]),dict(hi,delta=.2)):
            self.assertEqual(fs.gate(hi,v,[True])['response'],'not_identified')
