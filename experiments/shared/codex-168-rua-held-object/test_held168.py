from copy import deepcopy
import unittest

from exam168 import session, panel as p
import vla_diag_rua_held as held
from vla_diag_rua_held import cli


def perfect():
    # Evaluator-only positive control, never passed to the worker process.
    spec=p.frozen()[0]
    doc=held.control('A')
    for row in spec['rows']:
        for t in p.TASKS:
            for j,k in enumerate(row['refs'][t]):
                d=p.expected(row,t)
                doc['answers'][k]='AB'[p.order(t,bool(j)).index(d)]
    return doc


class Held(unittest.TestCase):
    def test_schedule(self):
        spec,texts=p.frozen()
        self.assertEqual(len(set(texts.values())),6)
        self.assertEqual(len(session.keys('pilot')),12)
        self.assertEqual(len(session.keys('rest')),150)
        for k in session.keys('pilot'):
            r=spec['rows'][spec['inputs'][k]['index']]
            self.assertEqual((r['split'],r['landing']),('living_dev','plate'))
        for r in spec['rows']:
            for t in p.TASKS:
                for k,gray in zip(r['refs'][t],spec['gray'][t],strict=True):
                    self.assertEqual(texts[k],texts[gray])
                    self.assertNotEqual(k,gray)
                    self.assertNotIn('Current gripper opening:',texts[k])
                    self.assertNotIn('Tools requested:',texts[k])

    def test_physical_reversals(self):
        rows=p.frozen()[0]['rows']
        for i,j in p.pairs(rows):
            a,b=rows[i],rows[j]
            self.assertTrue(all(a[k]==b[k] for k in ('split','layout','landing')))
            self.assertNotEqual(a['rgb'],b['rgb'])
            self.assertNotEqual(a['item'],b['item'])
            for t in p.TASKS:
                self.assertNotEqual(p.expected(a,t),p.expected(b,t))
            for r in (a,b):
                self.assertEqual(p.expected(r,r['item']),'direct')
                self.assertEqual(p.expected(r,('cream_cheese' if r['item']=='chocolate_pudding' else 'chocolate_pudding')),
                                 'delegate')

    def test_card(self):
        report=cli.score(perfect(),session)
        self.assertEqual(report['questions'],162)
        for k,(n,pairs) in p.SPLITS.items():
            r=report['splits'][k]
            self.assertEqual((r['pairs'],len(r['unpaired'])),(pairs,n-2*pairs))
            self.assertEqual(r['rgb']['joint'],p.fraction(pairs,pairs))
            for label,b in [('identify',2),('action',4)]:
                self.assertEqual(r['rgb'][label]['both_images'],p.fraction(b*pairs,b*pairs))
                self.assertEqual(r['rgb'][label]['correct'],p.fraction(b*n,b*n))
                self.assertEqual(r['gray'][label]['both_images']['n'],0)
                self.assertEqual(r['gray_to_rgb'][label]['gained'],n*b//2)

    def test_text_only_cannot_pass_identical_words(self):
        doc=held.control('B')
        for k,text in p.frozen()[1].items():
            doc['answers'][k]='A' if 'pudding' in text.lower() else 'B'
        r=cli.score(doc,session)['splits']['living_transfer']
        for kind,n in [('identify',32),('action',64)]:
            self.assertEqual(r['rgb'][kind]['correct'],p.fraction(n//2,n))
            self.assertEqual(r['rgb'][kind]['both_images']['n'],0)
            self.assertEqual(r['gray_to_rgb'][kind]['gained'],0)

    def test_abstention_and_incomplete(self):
        d=held.control('INVALID')
        r=cli.score(d,session)['splits']['main']['rgb']['action']
        self.assertEqual(r['invalid'],24)
        self.assertIsNone(r['correct_when_valid']['rate'])
        for m in ('RETRY',None):
            doc=deepcopy(d)
            key=next(iter(doc['answers']))
            if m is None:
                del doc['answers'][key]
            else:
                doc['answers'][key]=m
            with self.assertRaises(ValueError):
                cli.score(doc,session)

    def test_separates_naming_from_control(self):
        d=perfect()
        for r in p.frozen()[0]['rows']:
            for k in r['refs']['identify']:
                d['answers'][k]='INVALID'
        result=cli.score(d,session)['splits']['living_transfer']['rgb']
        self.assertEqual((result['action']['complete_pairs']['n'],result['identify']['complete_pairs']['n'],
                          result['joint']['n']),(8,0,0))

    def test_reject_duplicate(self):
        r=p.frozen()[0]['rows'][0]
        with self.assertRaises(ValueError):
            p.pairs([r,r.copy()])
