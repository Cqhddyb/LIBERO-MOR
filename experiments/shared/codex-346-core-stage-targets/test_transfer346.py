from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score346 as audit
from score346 import transfer as t, x, digest


class Outcomes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proofs,_,runs = audit.panels()
        cls.proof,cls.after,cls.prior = proofs['A0D1'],runs['A0D1'],runs['zero']

    def score(self,after,prior=None):
        return t.score(self.proof,digest(self.proof),after,prior)

    def test_same_reference_not_exposure(self):
        report = self.score(self.after,self.prior)
        self.assertEqual(report['reference']['own_exposure'],'unknown')
        self.assertIsNone(report['pretraining_zero_shot'])
        self.assertEqual(report['results'][x.MIXED]['all_four']['starts'],20)
        self.assertEqual(report['results'][x.NEITHER]['all_four']['starts'],5)

    def test_no_reference(self):
        self.assertIsNone(self.score(self.after)['reference'])

    def test_no_imputation(self):
        card,rows = self.after
        bad = self.proof['requests'][0]['id']
        self.assertRaises(ValueError,self.score,(card,[r for r in rows if r['episode_id']!=bad]))
        self.assertRaises(ValueError,self.score,(card,rows+rows[:1]))

    def test_bad_comparator(self):
        for key in ['file_sha256','start']:
            ref = deepcopy(self.prior)
            if key=='start':
                for row in ref[1]:
                    if row['episode_id']==self.proof['requests'][0]['id']:
                        row['handover_state_sha256'] = digest('not matched')
            else:
                ref[0]['provenance']['adapter'][key] = digest('different adapter')
            self.assertRaises(ValueError,self.score,self.after,ref)
        self.assertRaises(ValueError,self.score,self.after,self.after)

    def test_no_denominator(self):
        self.assertIsNone(t.matrix([(False,True)])['right_given_left'])
        self.assertRaises(ValueError,t.matrix,[(True,None)])

    def test_tied_grasp_not_a_choice(self):
        card,rows = deepcopy(self.prior)
        _,base = t.extract(card,rows)
        r = next(r for r in rows if base.get(r['episode_id'],{}).get('requested_first'))
        r['probe_events']['first_grasp_label'] = 'other'
        _,new = t.extract(card,rows)
        self.assertFalse(new[r['episode_id']]['requested_first'])
