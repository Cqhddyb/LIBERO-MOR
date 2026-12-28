from copy import deepcopy
import unittest

import card184 as c
import exam181


class Actions(unittest.TestCase):
    def test_stable_snapshot(self):
        for m,r in c.check()['results'].items():
            self.assertEqual((r['new_calls'],r['new_episodes']),(0,0))
            rgb = r['transfer']['rgb']
            self.assertEqual(rgb['overall']['worker']['both_requests']['n'],0)
            self.assertEqual(rgb['overall']['first']['all_four']['n'],28)
            self.assertEqual(rgb['overall']['consensus']['all_four']['n'],rgb['by_name']['right']['states'])
            self.assertEqual(len(rgb['layouts']),8)
            for mode in c.x.rule.MODES:
                t = rgb['overall'][mode]
                for key in ('both_images','both_requests','correct','full_pairs'):
                    for field in ('n','d'):
                        self.assertEqual(t[key][field],sum(q['rgb']['overall'][mode][key][field]
                                         for k,q in r['splits'].items() if k.endswith('_transfer')))

    def test_constant_letter_causes_abstention(self):
        k = c.x.score(exam181.control('A'))['transfer']['rgb']
        self.assertEqual(k['by_name']['conflict']['states'],28)
        self.assertIsNone(k['overall']['consensus']['correct_if_answered']['rate'])
        self.assertEqual(k['overall']['consensus']['unanswered'],112)
        self.assertEqual(k['overall']['first']['both_images']['n'],0)

    def test_worker_cannot_affect_rule(self):
        d = exam181.control('A')
        before = c.x.score(d)['transfer']['rgb']
        for row in c.x.panel.frozen()[0]['rows']:
            for target in c.x.panel.base.OBJECTS:
                for key in row['refs'][target]:
                    d['answers'][key] = 'INVALID'
        after = c.x.score(d)['transfer']['rgb']
        self.assertEqual(after['overall']['worker']['coverage']['n'],0)
        for mode in ('first','second','consensus'):
            self.assertEqual([x[mode] for x in before['cases']],[x[mode] for x in after['cases']])

    def test_wrong_roster_missing_or_unknown(self):
        for field in ('roster','missing','unknown'):
            doc = deepcopy(exam181.control('INVALID'))
            k = next(iter(doc['answers']))
            if field=='missing':
                del doc['answers'][k]
            elif field=='roster':
                doc['roster'] = '0'*64
            else:
                doc['answers'][k] = 'DIRECT'
            with self.assertRaises(ValueError):
                c.x.score(doc)
