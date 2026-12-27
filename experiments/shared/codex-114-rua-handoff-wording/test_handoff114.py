from copy import deepcopy
import unittest

from exam114 import frozen, physics, run


class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.rows = frozen.checked()

    def test_matched_arms(self):
        self.assertEqual(self.doc, physics.DOC)
        self.assertEqual(len(set(physics.HELLO['keys'])), 64)
        for i in range(0,64,4):
            a, b, c, d = self.doc['jobs'][i:i+4]
            self.assertNotEqual(a['arm'], c['arm'])
            for x,y in [(a,c), (b,d)]:
                self.assertEqual({k:x[k] for k in ('parent','prefix','segment','queries')},
                                 {k:y[k] for k in ('parent','prefix','segment','queries')})
                self.assertNotEqual(x['key'],y['key'])
        self.assertEqual(len({j['segment'] for j in self.doc['jobs']}),1)

    def test_wording(self):
        a,b = [frozen.read_note(x)['text'] for x in frozen.ARMS]
        self.assertEqual(a.replace('status: returned.', 'status: completed.'), b)
        self.assertNotEqual(a,b)
        for text in (a,b):
            self.assertNotIn('success',text)
            self.assertNotIn('fault',text)
        with self.assertRaises(ValueError):
            run(None,None,None,8)

    def test_not_an_outcome_or_unearned_receipt(self):
        rows = deepcopy(self.rows)
        for r in rows:
            r['physical'] = dict(prefixes=r['physical']['prefixes'])
            r['online']['decisions'] = r['online']['decisions'][:3]
            r['online']['receipts'] = r['online']['receipts'][:12]
        self.assertEqual(frozen.build(rows), self.doc)
        rows[0]['online']['receipts'][11][1] -= 1
        with self.assertRaises(ValueError):
            frozen.build(rows)
