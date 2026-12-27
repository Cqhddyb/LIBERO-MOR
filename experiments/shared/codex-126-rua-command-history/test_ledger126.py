import unittest

import card126 as card
from exam126 import locked, verify


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = locked()

    def setUp(self):
        self.doc = card.source.rebuilt.r.pinned(card.HERE/'8b.json',card.LEDGER)

    def test_bound(self):
        result = card.build(self.spec,self.doc)
        self.assertEqual(result['model']['total'],72)
        self.assertEqual(sum(result['model']['history_pairs'].values()),24)
        for v in result['model']['fixed_text_image'].values():
            self.assertEqual(sum(v.values()),12)

    def test_substituted_reply(self):
        self.doc['records'][6] = self.doc['records'][0]
        with self.assertRaises(ValueError):
            verify(self.spec,self.doc,72)

    def test_wrong_button(self):
        reply = self.doc['records'][-1]['reply']
        reply['button'] = 'B' if reply['button']=='A' else 'A'
        with self.assertRaises(ValueError):
            card.build(self.spec,self.doc)

    def test_wrong_gate(self):
        next(iter(self.doc['gates'].values()))['max_new_tokens'] = 13
        with self.assertRaises(ValueError):
            verify(self.spec,self.doc,72)


if __name__=='__main__':
    unittest.main()
