from collections import Counter
from copy import deepcopy
import unittest

from exam111 import frozen, physics, run


class CrossObject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.rows = frozen.checked()

    def test_split(self):
        self.assertEqual(self.doc, physics.DOC)
        self.assertEqual({c.init for c in physics.PLAN}, {2, 3, 4})
        self.assertEqual(len({c.key for c in physics.PLAN}), 96)
        self.assertFalse(set(self.doc['practice']) & {j['parent'] for j in physics.JOBS})
        self.assertEqual(Counter(j['condition'] for j in physics.JOBS), {c: 24 for c in frozen.CONDITIONS})
        self.assertEqual(Counter(j['condition'] for j in physics.JOBS[::8]), {c: 3 for c in frozen.CONDITIONS})

    def test_note_routing(self):
        for j, c in zip(physics.JOBS, physics.PLAN, strict=True):
            source = int(j['arm'][0])
            self.assertEqual(source == c.item, j['condition'].startswith('same_'))
            self.assertEqual(j['note'], frozen.read_note(j['arm'])['digest'])
            self.assertEqual(self.rows[j['index']-8]['key'], j['parent'])
            self.assertEqual(j['condition'].split('_')[1], j['arm'].split('_')[1])

    def test_only_result_is_hidden(self):
        for source in ('0', '1'):
            a, b = (frozen.read_note(source+'_'+feedback) for feedback in ('shown', 'masked'))
            self.assertEqual(set(a), {'text', 'digest'})
            x, y = a['text'].splitlines(), b['text'].splitlines()
            self.assertEqual(len(x), 5)
            self.assertEqual([x[0]]+[line.rsplit(' ', 1)[0]+' ?' for line in x[1:]], y)
            self.assertEqual(sum('RETRY' in s and s.endswith(' PASS') and '0.977' not in s for s in x), 1)
            self.assertNotEqual(a['digest'], b['digest'])

    def test_no_exam_outcome_in_design(self):
        rows = deepcopy(self.rows)
        for r in rows[8:]:
            del r['physical']['process']
            del r['online']['decisions'][3]
        self.assertEqual(frozen.build(rows), self.doc)
        with self.assertRaises(ValueError):
            frozen.notes(rows[8:16])
        with self.assertRaises(ValueError):
            run(None, None, None, 4)
