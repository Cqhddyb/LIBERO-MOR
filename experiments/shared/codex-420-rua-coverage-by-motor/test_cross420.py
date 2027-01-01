"""Test matched estimates and fail-closed behavior without a simulator or trained policy."""
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import cross420 as c


def group(bits=(False,False,False,True)):
    rows = []
    for name,success in zip(c.CELLS,bits,strict=True):
        exposure,mode = name.split('_')
        for j in range(2):
            rows.append(dict(pair='test',side=j,surface='main',packet='same'+str(j),mover='m',reference='ab'[j],
                             pool='main' if exposure=='covered' else 'kitchen',exposure=exposure,mode=mode,
                             group='study' if mode=='routed' else None,right_head=True,touched=True,strict=success,
                             nominal=success,opposite=False,low_impact=success,protected=False,released20=success,
                             ever_lost=False,lost_at_end=False))
    return rows


class TestCross(unittest.TestCase):
    def test_phase_includes_both_instructions(self):
        design = c.read(c.HERE/'design.json')
        plans = {p:{a:dict(registration=dict(jobs=[dict(pair=pair,side=j)
                  for pair in design['tests'][a.split('-')[0]][p] for j in (0,1)])) for a in c.ARMS} for p in c.PHASES}
        self.assertEqual([c.expected_size(plans,p) for p in c.PHASES],[24,168])
        for arm in plans['pilot'].values():
            arm['registration']['jobs'] = arm['registration']['jobs'][::2]
        with self.assertRaises(ValueError):
            c.expected_size(plans,'pilot')

    def test_all_binary_patterns(self):
        for bits in product((False,True),repeat=4):
            a,b,d,e = bits
            part = c.summarize(group(bits))
            score = part['effects']['strict']
            self.assertEqual(score['interaction_net'],2*((e-d)-(b-a)))
            self.assertEqual(score['interaction_n'],2)
            self.assertEqual(score['coverage_pooled']['net'],2*(d-a))
            self.assertEqual(score['coverage_routed']['net'],2*(e-b))
            self.assertEqual(score['routing_covered']['loss'],2*int(d and not e))
            self.assertEqual(score['routing_substitute']['gain'],2*int(not a and b))
            for k,v in zip(c.CELLS,bits):
                self.assertEqual(part['cells'][k]['both'],int(v))

    def test_decline_incomplete_or_mixed(self):
        for rows in (group()[:-1],group()*2,[]):
            with self.assertRaises(ValueError):
                c.summarize(rows)
        for field,value in [('right_head',False),('packet','other'),('pool','other'),('group','other'),
                            ('reference','c'),('surface','other'),('strict',1)]:
            rows = group()
            rows[-1][field] = value
            with self.assertRaises(ValueError):
                c.summarize(rows)

    def test_hash_is_mover_and_variant_specific(self):
        fit = c.read(c.HERE/'fit.json')['main-routed']
        s = dict(screen=dict(start=dict(gaps_um=[1,-1])))
        r = dict(surface='main',mover='butter',side=1)
        t = dict(blocks=[dict(writer='skill' if j<10 else 'direct',packet='x') for j in range(14)],
                 commands=fit['heads'][1][0][1])
        c.annotate(s,r,t,fit)
        self.assertEqual((r['exposure'],r['group'],r['right_head']),('covered','main',True))
        t['commands'] = fit['heads'][1][1][1]
        with self.assertRaises(ValueError):
            c.annotate(s,r,t,fit)
        t['commands'] = fit['heads'][1][0][1]
        t['blocks'][9]['writer'] = 'direct'
        with self.assertRaises(ValueError):
            c.annotate(s,r,t,fit)

    def test_keep_partial_spent(self):
        with TemporaryDirectory() as tmp:
            plan = dict(registration=dict(jobs=[dict(key=k) for k in ('a','b')]))
            root = Path(tmp)
            c.fresh(plan,root)
            (root/'b').mkdir()
            with self.assertRaises(ValueError):
                c.fresh(plan,root)
            with self.assertRaises(FileExistsError):
                c.save(root/'b'/'spent',1)
                c.save(root/'b'/'spent',1)

    def test_contrast_rejects_padding(self):
        with self.assertRaises(ValueError):
            c.contrast({'1':True},{'2':False})
        with self.assertRaises(ValueError):
            c.contrast({'1':None},{'1':False})


if __name__=='__main__':
    unittest.main()
