"""Counterexamples only. No partial reads of registered results."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from independent252 import recount
from test_precision252 import triple, fake, p


class Independent(unittest.TestCase):
    def test_agrees_with_main_for_different_opportunities(self):
        a,b,c = triple(),triple(),triple()
        b['q127'] = fake('q127',259,False,True,1,10.3)
        b['f32'] = fake('f32',120,False,False)
        c['f32'] = fake('f32',None,False,None)
        c['q7'] = fake('q7',150,True,True,3,1.)
        panel = [a,b,c]
        counts = recount(panel)
        self.assertEqual(counts,p.panel(panel))
        self.assertIsNone(counts['vs_original']['q7']['strict20'])
        self.assertEqual(counts['vs_original']['q127']['strict20']['right_only'],1)
        self.assertEqual(counts['by_mode']['q127']['lost_after_pass']['rate'],1.)
        self.assertEqual(counts['by_mode']['q127']['opportunities']['late'],2)
        self.assertEqual(counts['by_mode']['q7']['counts']['tolerant'],0)

    def test_losing_after_a_pass_at_the_horizon_is_impossible(self):
        r = triple()
        r['q127'] = fake('q127',260,False,True)
        for count in (recount,p.panel):
            with self.assertRaises(ValueError):
                count([r])

    def test_does_not_trust_derived_flags(self):
        for k in ('first_pass','tolerant'):
            r = triple()
            r['f32']['physical']['process']['quality'][k] = False
            with self.assertRaises(ValueError):
                recount([r])

    def test_null_not_failure(self):
        r = triple()
        r['q127']['physical']['process']['terminal']['strict20'] = False
        with self.assertRaises(ValueError):
            recount([r])

    def test_tied_totals_are_not_pairwise_agreement(self):
        a,b = triple(),triple()
        b['f32'] = fake('f32',None,False,None)
        b['q7'] = fake('q7',257,True,True)
        result = recount([a,b])
        self.assertEqual(result['vs_original']['q7']['paired']['strict'],
                         {'both':0,'neither':0,'n':2,'left_only':1,'right_only':1})
        altered = deepcopy([a,b])
        altered[0]['q7'],altered[1]['q7'] = altered[1]['q7'],altered[0]['q7']
        self.assertEqual(result['by_mode'],recount(altered)['by_mode'])
        self.assertNotEqual(result['vs_original'],recount(altered)['vs_original'])

    def test_signed_zero_does_not_create_motion(self):
        r = triple()
        r['q7']['wire'] = dict(first=None,first_wire=121,changed_ticks=0,changed_values=0,signed_zero=1,
                               squared=0.,max_abs=0.)
        r['q7']['change'] = dict(first_state=None,different_end=False,different_states=0)
        r['q7']['physical'] = deepcopy(r['f32']['physical'])
        self.assertEqual(recount([r]),p.panel([r]))
        r['q7']['change']['first_state'] = 121
        with self.assertRaises(ValueError):
            recount([r])


if __name__=='__main__':
    unittest.main()
