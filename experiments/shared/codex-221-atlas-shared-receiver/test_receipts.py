from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import card221 as c


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = c.read(c.HERE/'pilot.json')

    def test_no_export_from_partial(self):
        result = c.aggregate(self.pilot)
        self.assertIsNone(result['summary'])
        with TemporaryDirectory() as t:
            with self.assertRaises(ValueError):
                c.export(Path(t)/'partial',result)
        self.assertRaises(ValueError,c.aggregate,self.pilot+[self.pilot[0]])

    def test_real_interruption_not_predicate_loss(self):
        rows = [c.annotate(i,d) for i,d in enumerate(self.pilot)]
        self.assertEqual([r['loss_ticks'] for r in rows],[3,0,3,1])
        table = c.summarize(rows)
        self.assertEqual(table['first']['exploratory'],dict(predicate=0,direct_contact=3,finger=0,only_direct_contact=3))
        self.assertEqual((table['first']['retained'],table['first']['lost'],table['witnessed']),(4,0,4))

    def test_changed_witness(self):
        moved = deepcopy(self.pilot[0])
        moved['physical']['events'][0][0] += 1
        moved['replay'] = c.sha(c.encode(moved['physical']))
        self.assertRaises(ValueError,c.annotate,0,moved)
        self.assertRaises(ValueError,c.annotate,0,self.pilot[1])

    def test_reset_aligned(self):
        doc = c.check()
        self.assertEqual(doc['new_scenes'],0)
        self.assertEqual(doc['new_policy_trials'],0)
        if doc['summary']:
            s = doc['summary']
            self.assertEqual(sorted(s['accepted']+s['unconfirmed']),list(range(82)))
            self.assertEqual(sum(x['n'] for x in s['cells'].values()),82)
            self.assertEqual(s['all']['semantics'],61)
            self.assertEqual(s['all']['witnessed'],len(s['accepted']))
            self.assertEqual(s['outside_pilot']['n'],78)

    def test_distinct_semantics_and_independent_recount(self):
        import independent221
        counts = independent221.audit()
        self.assertEqual((counts['controls'],counts['witnessed'],counts['witnessed_semantics']),(82,74,58))
        self.assertEqual(c.sha(c.encode(c.check())),'a6213fc1d1dd89894b1e51c8a29f7ff960be5c1b9c07a49ae3de3ff1868539f7')

    def test_real_predicate_not_contact(self):
        docs = c.evidence()
        predicate = c.annotate(47,docs[47])
        self.assertTrue(predicate['strict'])
        self.assertFalse(predicate['witnessed'] or predicate['settled_second_end'])
        self.assertEqual(docs[47]['physical']['streams']['atoms']['br'][-10:],'1'*10)
        contact = c.annotate(48,docs[48])
        self.assertFalse(contact['strict'] or contact['witnessed'])
        self.assertEqual(docs[48]['physical']['streams']['atoms']['br'][-10:],'2'*10)

    def test_export_only_witnesses(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)/'requests'
            doc = c.check(out=out)
            manifest = c.read(out/'manifest.json')
            self.assertEqual([r['index'] for r in manifest['entries']],doc['summary']['accepted'])
            self.assertEqual(len(list(out.glob('*/episode.bddl'))),74)
            self.assertFalse((out/'047').exists())
            self.assertRaises(FileExistsError,c.export,out,doc)
