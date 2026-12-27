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

class PublishedHandoff(unittest.TestCase):
    def test_complete_recount(self):
        import card114 as card
        report = card.check()
        self.assertEqual(report['benchmark_practice'], 0)
        self.assertEqual(report['new_autonomous_episodes'], 0)
        self.assertEqual(report['cost']['replay_count'], 64)
        self.assertEqual(report['cost']['model_calls'], 128)
        self.assertEqual(report['returned_to_completed']['all']['matched'], 32)
        self.assertEqual(sum(report['recovery_input_token_delta'].values()), 32)

    def test_modified_log_meter_or_parent(self):
        import card114 as card
        data = card.gzip.decompress((card.HERE/'branches.json.gz').read_bytes())
        for kind in ('missing', 'wrong_note', 'wrong_ticks', 'wrong_usage', 'wrong_parent'):
            doc = card.json.loads(data)
            item = doc['records'][6]
            if kind == 'missing':
                doc['records'].pop()
            elif kind == 'wrong_note':
                item['queries'][0]['note'] = '1'*64
            elif kind == 'wrong_ticks':
                item['row']['online']['receipts'][10][2] += 1
            elif kind == 'wrong_usage':
                item['trace']['model_usage']['by_source']['gateway'][0]['tokens'] += 1
            else:
                item['row']['physical']['prefixes']['240'][1] = '0'*64
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                card.summary(doc)
