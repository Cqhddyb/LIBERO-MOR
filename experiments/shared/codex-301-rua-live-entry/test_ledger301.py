"""Recount the public non-scoring ledger and require even partial paths to match."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_online as app

LOCK = 'fbabcd61b665dd3a76730a177f88319d8c7655dfdf041117022ff5a2c30c66f8'


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = app.read(HERE/'selftest.json')

    def test_replay(self):
        report = app.score(self.book,LOCK)
        self.assertIsNone(report['score'])
        self.assertEqual([report[k] for k in ('positions','grants','ticks','questions')],[4,9,2520,7])
        self.assertEqual([r['replay']['ticks'] for r in self.book['records']],[280,560,840,840])
        self.assertEqual(report['timing']['sim']['total'],126_000_000_000)
        self.assertIsNone(report['timing']['worker_per_call'])

    def test_censored(self):
        for i in (0,1):
            b = deepcopy(self.book)
            v = b['records'][i]
            v['physical'] = v['replay']['physical'] = app.pin('truncated differently')
            b['digest'] = app.pin(b['records'])
            with self.assertRaises(ValueError):
                app.score(b,LOCK)

    def test_measured(self):
        for i in (2,3):
            b = deepcopy(self.book)
            v = b['records'][i]['receipt']['outcome']
            v['strict'] = not v['strict']
            b['digest'] = app.pin(b['records'])
            with self.assertRaises(ValueError):
                app.score(b,LOCK)

    def test_wrong_position(self):
        b = deepcopy(self.book)
        b['records'].reverse()
        b['digest'] = app.pin(b['records'])
        with self.assertRaises(ValueError):
            app.score(b,LOCK)

    def test_worker_substitution(self):
        b = deepcopy(self.book)
        b['plan']['program'] = app.pin('other worker')
        with self.assertRaises(ValueError):
            app.score(b,app.pin(b['plan']))


if __name__=='__main__':
    unittest.main()
