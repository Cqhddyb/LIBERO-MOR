from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit255 as f


class TestFit(unittest.TestCase):
    def test_assignment(self):
        arms = [f.plan(h) for h in range(3)]
        self.assertEqual(f.digest(arms),'2459cb2d9781a68362481cf065eb0cdc0526c856cb50922e6077a286cf56046f')
        self.assertEqual(len({a['adapter']['interface']['revision'] for a in arms}),3)
        self.assertEqual(len({tuple(x['key']) for a in arms for x in a['inputs']}),12)
        for arm in arms:
            self.assertEqual(len(arm['inputs']),8)
            for row in arm['inputs']:
                t,i,layout,letter = row['key']
                self.assertIn(i,range(20,40))
                self.assertNotEqual(arm['held'],f.p.corpus.target_id(tuple(row['key'])))

    def test_protected_plan(self):
        doc = f.read(f.INPUTS)
        for field in ('state8','key','ref'):
            modified = deepcopy(doc)
            modified[1][7][field] = 0
            with patch.object(f,'read',return_value=modified), self.assertRaises(ValueError):
                f.plan(1)

    def test_incomplete_or_wrong_snapshot(self):
        for h in [True,3,-1]:
            with self.assertRaises(ValueError):
                f.selected(h)
        for h in range(3):
            doc = dict(plan=f.plan(h),rows=[],ledger='0'*64)
            with self.assertRaisesRegex(ValueError,'incomplete'):
                f.validate(doc,h)
            with self.assertRaisesRegex(ValueError,'wrong fit plan'):
                f.validate(doc,(h+1)%3)
        with self.assertRaises(ValueError):
            f.summary([])

    def test_loss_alone_never_qualifies(self):
        docs = []
        for h in range(3):
            rows = [dict(key=x['key'],first=x['key'][-1],score=dict(strict=False,other_run3=False))
                    for x in f.plan(h)['inputs']]
            docs.append(dict(rows=rows))
        with patch.object(f,'validate',return_value='fixture'):
            for r in docs[0]['rows'][:2]:
                r['first'] = 'none'
            result = f.summary(docs)
            self.assertTrue(result['eligible'])
            self.assertEqual(result['arms'][0]['strict'],0)
            docs[0]['rows'][2]['first'] = 'none'
            result = f.summary(docs)
            self.assertFalse(result['eligible'])
            self.assertFalse(result['can_issue'])
            self.assertIsNone(result['held_out_score'])


if __name__=='__main__':
    unittest.main()
