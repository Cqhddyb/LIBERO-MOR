import json
from copy import deepcopy
import unittest

from bank_audit import HERE
import vla_diag_atlas_rua_card as card


class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = card.layouts.development()['rows']
        cls.inv = json.loads((HERE/'release_dev.json').read_bytes())['inventory']

    def test_distinct_denominators(self):
        p = card.section(self.rows,self.inv)
        self.assertEqual(p['routing']['any']['requests'],card.ratio(3,4))
        self.assertEqual(p['routing']['any']['cells'],card.ratio(6,8))
        self.assertEqual(p['invalid_format'],card.ratio(3,22))
        self.assertEqual(p['declaration']['false_done_given_failure'],card.ratio(5,5))
        self.assertEqual(p['declaration']['false_done_given_done'],card.ratio(5,8))
        self.assertEqual(p['release']['rescued'],card.ratio(3,3))
        self.assertEqual(p['release']['rescued_from_retract'],card.ratio(2,3))
        self.assertEqual(p['release']['rescued_from_invalid'],card.ratio(1,3))
        self.assertEqual(p['groups']['all']['strict'],card.ratio(3,8))
        self.assertIsNone(p['groups']['fault']['strict20']['rate'])

    def test_missing_fork_and_duplicates(self):
        with self.assertRaisesRegex(ValueError,'incomplete'):
            card.section(self.rows,self.inv[:-1])
        with self.assertRaisesRegex(ValueError,'duplicate'):
            card.section(self.rows+self.rows,self.inv)
        wrong = deepcopy(self.inv)
        wrong[0]['matched'] = False
        with self.assertRaisesRegex(ValueError,'unmatched'):
            card.section(self.rows,wrong)

    def test_empty_opportunity(self):
        p = card.section(self.rows[2:4],self.inv[1:2])
        self.assertEqual(p['release']['eligible'],card.ratio(0,1))
        self.assertIsNone(p['release']['rescued']['rate'])
        self.assertIn('N/A',card.fmt(p['release']['rescued']))


if __name__ == '__main__': unittest.main()
