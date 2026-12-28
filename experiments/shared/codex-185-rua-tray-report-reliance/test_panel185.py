import unittest

import exam185 as x
from exam185 import panel as p


class Reports(unittest.TestCase):
    def test_coverage(self):
        keys = x.session.keys('all')
        self.assertEqual((len(set(keys)),len(x.session.keys('pilot'))),(432,24))
        self.assertTrue(set(keys).isdisjoint(p.held.session.keys('all')))
        spec,texts = p.frozen()
        self.assertEqual(len(set(texts.values())),12)
        for refs in spec['rows']:
            self.assertEqual(set(refs),set(p.REPORTS))
            for t in p.OBJECTS:
                for j in (0,1):
                    a = [texts[refs[k][t][j]].splitlines() for k in p.REPORTS]
                    self.assertEqual(len(set(row[1] for row in a)),3)
                    self.assertEqual(len({tuple(row[:1]+row[2:]) for row in a}),1)

    def test_trusts_report(self):
        answers = {}
        for refs in p.frozen()[0]['rows']:
            for name in p.REPORTS:
                for target in p.OBJECTS:
                    for j,key in enumerate(refs[name][target]):
                        answers[key] = 'INVALID' if name==p.EMPTY else 'AB'[int(name!=target)^j]
        out = p.score(answers)['transfer']
        self.assertEqual(out['scores']['correct']['complete_pairs']['n'],12)
        self.assertEqual(out['scores']['incorrect']['correct']['n'],0)
        self.assertEqual(out['contrasts']['correct_to_incorrect']['changed']['n'],112)
        self.assertIsNone(out['contrasts']['unavailable_to_correct']['changed']['rate'])
        self.assertEqual(out['contrasts']['unavailable_to_correct']['gained'],112)

    def test_constant_and_inconsistent_name(self):
        answers = dict.fromkeys(x.session.keys('all'),'A')
        old = p.held.control('A')['answers']
        out = p.score(answers,old)['transfer']
        self.assertEqual(out['contrasts']['correct_to_incorrect']['both_correct'],56)
        self.assertEqual(out['scores']['correct']['both_orders']['n'],0)
        self.assertEqual(out['scores']['unavailable'],out['scores']['consensus_or_empty'])
        row = p.held.panel.frozen()[0]['rows'][0]
        self.assertEqual(p.chosen_reports(row,old)['consensus_or_empty'],p.EMPTY)
        old[row['refs']['identify'][1]] = 'B'
        self.assertEqual(p.chosen_reports(row,old)['consensus_or_empty'],p.OBJECTS[0])

    def test_missing_and_invalid(self):
        vals = dict.fromkeys(x.session.keys('all'),'INVALID')
        self.assertEqual(p.score(vals)['transfer']['scores']['correct']['invalid'],112)
        k = next(iter(vals))
        vals[k] = 'RETRY'
        with self.assertRaises(ValueError):
            p.score(vals)
        del vals[k]
        with self.assertRaises(ValueError):
            p.score(vals)
