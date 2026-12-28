import unittest

import exam181 as x
from exam181 import cli, panel, session


class Checks(unittest.TestCase):
    def test_registration(self):
        a,b = session.keys('pilot'),session.keys('rest')
        self.assertEqual((len(a),len(b)),(12,204))
        self.assertEqual(len(set(session.keys('all'))),222)
        self.assertEqual(set(a+b).intersection(panel.base.frozen()[0]['inputs']),set())
        self.assertEqual({panel.frozen()[0]['inputs'][k]['index'] for k in a},{0,3})
        self.assertEqual([len(x.reference()[m][1]) for m in x.MODELS],[6,6])

    def test_constant(self):
        r = cli.score(x.control('A'),session)['transfer']
        self.assertEqual((r['pairs'],len(r['unpaired'])),(12,4))
        for key,n in (('identify',56),('action',112)):
            m = r['rgb'][key]
            self.assertEqual(m['correct'],panel.base.fraction(n//2,n))
            self.assertEqual(m['both_images']['n']+m['both_orders']['n']+m['complete_pairs']['n'],0)
            self.assertEqual(r['gray_to_rgb'][key]['gained'],0)
        self.assertEqual(r['rgb']['both_requests']['n'],0)

    def test_perfect_and_scrambled(self):
        doc = x.control('A')
        for r in panel.frozen()[0]['rows']:
            for task,refs in r['refs'].items():
                for j,k in enumerate(refs):
                    order = panel.base.order(task,bool(j))
                    doc['answers'][k] = 'AB'[order.index(panel.base.expected(r,task))]
        result = cli.score(doc,session)
        self.assertEqual(result['transfer']['rgb']['joint'],panel.base.fraction(12,12))
        for name,part in result['splits'].items():
            self.assertEqual((part['states'],part['pairs']),panel.SPLITS[name])
        for r in panel.frozen()[0]['rows']:
            for k in r['refs']['identify']:
                doc['answers'][k] = 'INVALID'
        t = cli.score(doc,session)['transfer']['rgb']
        self.assertEqual((t['action']['complete_pairs']['n'],t['identify']['invalid'],t['joint']['n']),(12,56,0))

    def test_missing_and_illegal(self):
        doc = x.control('INVALID')
        self.assertIsNone(cli.score(doc,session)['transfer']['rgb']['action']['correct_when_valid']['rate'])
        k = panel.frozen()[0]['controls'][0]
        doc['answers'][k] = 'RETRY'
        with self.assertRaises(ValueError):
            cli.score(doc,session)
        del doc['answers'][k]
        with self.assertRaises(ValueError):
            cli.score(doc,session)

    def test_no_cross_room_pair(self):
        rows = panel.frozen()[0]['rows']
        self.assertEqual(panel.base.pairs([rows[i] for i in (0,7)]),[])
        self.assertEqual(panel.base.pairs([rows[i] for i in (0,3)]),[[0,1]])
