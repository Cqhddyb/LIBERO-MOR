"""Milestone boundaries, pair identities and native-report compatibility. Standard library only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit471 as audit
from audit471 import progress as p, digest, read
import vla_diag_rua as rua


def row(role, stop='passed', nominal=True, other=False):
    i = len(p.STEPS) if stop=='passed' else p.STEPS.index(stop)
    grade = dict(grips=[{'start':1}] if i else [], first_hold=23 if i>=2 else None,
                 first_lowered=24 if i>=3 else None, first_done=44 if i>=4 else None,
                 final20=i>=5, tolerant=i>=6, strict=i>=7, nominal20=nominal, safe=i>=6,
                 lost_after_done=i==4, regrasp=i==6, high_loss_ticks=0)
    return dict(quartet='unit',role=role,**p.milestones(grade,{'grips':[{}] if other else []}))


class TestProgress(unittest.TestCase):
    def test_no_opportunity(self):
        d = p.summarize([row(k,'grip',False) for k in range(4)])
        self.assertEqual(d['conditional']['grip'],dict(count=0,eligible=4,rate=0.))
        self.assertIsNone(d['conditional']['hold']['rate'])
        self.assertIsNone(d['nominal']['cross']['strict']['verified_given_nominal']['rate'])
        self.assertIn('hold: n/a', p.text(dict(summary=d))[0])

    def test_orthogonal_nominal(self):
        d = p.summarize([row(0,'grip',True,True),row(1,'passed',False),row(2,'strict'),row(3,'passed')])
        c = d['nominal']['cross']
        self.assertEqual((c['strict']['both'], c['strict']['nominal_only'], c['strict']['process_only']), (1,2,1))
        self.assertEqual(c['tolerant']['both'],2)
        self.assertEqual(d['nominal']['flags']['other_grip_only'],1)
        self.assertEqual(d['conditional']['strict']['eligible'],3)

    def test_each_missing_stage(self):
        for name in p.STEPS:
            rows = [row(k,name) for k in range(4)]
            d = p.summarize(rows)
            self.assertEqual(d['first_missing'][name],4)
            self.assertEqual(d['flags']['lost_after_done'],4 if name=='final_window' else 0)
        self.assertEqual(row(0)['first_confirmation']['grip'],3)

    def test_missing_and_duplicate(self):
        rows = [row(k) for k in range(4)]
        for bad in ([], rows[:-1], rows*2, [*rows[:3],rows[0]], [dict(v,quartet=str(i)) for i,v in enumerate(rows)]):
            self.assertRaises(ValueError,p.summarize,bad)
        self.assertRaises(ValueError,audit.paired,rows,rows[:3])
        self.assertRaises(ValueError,audit.paired,rows,rows*2)
        self.assertRaises(ValueError,audit.paired,rows,[dict(x,quartet='other') for x in rows])
        self.assertEqual(audit.paired(rows,list(reversed(rows)))['transitions'],{'passed -> passed':4})

    def test_impossible_order(self):
        grade = dict(grips=[{'start':30}], first_hold=19, first_lowered=20, first_done=42,
                     final20=True, tolerant=True, strict=True, nominal20=True, safe=True,
                     lost_after_done=False, regrasp=False, high_loss_ticks=0)
        for change in ({}, {'first_hold':None}, {'strict':True,'tolerant':False}, {'grips':[]}):
            self.assertRaises(ValueError,p.milestones,dict(grade,**change),{'grips':[]})

    def test_eligible_counts(self):
        self.assertRaises(ValueError,p.ratio,2,1)
        self.assertRaises(ValueError,p.ratio,True,1)
        self.assertRaises(ValueError,p.ratio,-1,4)
        d = [row(0,'hold'),row(1,'grip'),row(2,'lower'),row(3,'home_window')]
        self.assertEqual([v['eligible'] for v in p.summarize(d)['conditional'].values()],[4,3,2,1,0,0,0])
        d[0]['first_missing'] = 'passed'
        self.assertRaises(ValueError,p.summarize,d)

    def test_lift_preserves_native(self):
        card = rua.lift_example()
        self.assertEqual(card['report_sha256'],'9e9ee1f7d007f6e92f0919561bfd90e773278dcb85cec878fd52589f7caceb54')
        self.assertEqual(card['progress_sha256'],digest(card['progress']))
        self.assertIn('lower: 0/3',rua.text_card(card))
        altered = deepcopy(card)
        altered['progress']['summary']['requests']=3
        self.assertRaises(ValueError,rua.text_card,altered)
        altered['progress']['source_report']='0'*64
        altered['progress_sha256']=digest(altered['progress'])
        self.assertRaises(ValueError,rua.text_card,altered)

    def test_frozen_groups(self):
        out = read(audit.HERE/'summary.json')
        self.assertEqual(digest(out),'6adb6ab4537c610e3f78e732e6861a726fa17426abeee7115a42b11c77231e7a')
        self.assertEqual(len(out['groups']),9)
        self.assertEqual([out['live_to_inverse'][k]['both_nominal_different_strict'] for k in ('150','210')],[14,16])


if __name__=='__main__':
    unittest.main()
