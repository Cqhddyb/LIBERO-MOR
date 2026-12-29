import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit257 as a
from audit257 import entry as e


class TestEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = e.inventory('pilot')
        cls.full = e.inventory('full')
        cls.first = next(iter(cls.panel))

    def test_published(self):
        expected = e.gate.load((a.HERE/'entry.json').read_bytes())
        self.assertEqual(expected, a.report())
        self.assertFalse(expected['authorized'])
        self.assertEqual(2, sum(r['referenced'] is not None for r in expected['models'].values()))
        self.assertTrue(all(r['score'] is None for r in expected['models'].values()))

    def test_key_never_depends_on_order_or_kit(self):
        old = e.index_keys(self.full, a.SMOL)
        new = e.preview(dict(reversed(list(self.panel.items()))), a.SMOL, [])
        self.assertEqual(new['keys'], {k:old[k] for k in self.panel})
        self.assertEqual(len(set(new['keys'].values())), 12)
        self.assertIsNone(new['score'])
        self.assertFalse(new['authorized'])

    def test_one_attempt_blocks_the_panel(self):
        key = e.index_keys(self.panel, a.SMOL)[self.first]
        with self.assertRaisesRegex(ValueError, 'already claimed'):
            e.preview(self.full, a.SMOL, [key])

    def test_invalid_claim_ledger(self):
        for invalid in [None, {}, 'abc', ['unresolved'], [False]]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                e.preview(self.panel, a.SMOL, invalid)

    def test_malformed_identity(self):
        for args in (dict(reset_seed=True),dict(reset_seed=-1),dict(adapter='abc'),dict(policy='a'*41),
                     dict(suite='hidden'),dict(model_name='new')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                e.index_keys(self.panel, dict(a.SMOL, **args))

    def test_prevent_aliasing(self):
        renamed = dict(self.panel)
        renamed['aliased'] = renamed.pop(self.first)
        with self.assertRaises(ValueError):
            e.index_keys(renamed, a.SMOL)
        fake = copy.deepcopy(self.panel[self.first])
        fake['task']['request_id'] = 'new'
        with self.assertRaises(ValueError):
            e.index_keys(dict(self.panel, new=fake), a.SMOL)

    def test_reselection(self):
        for panel in (dict(reversed(list(self.panel.items()))),dict(list(self.panel.items())[1:])):
            with self.assertRaises(ValueError):
                a.subset(panel, self.full)

    def test_input_commitments(self):
        for name in ('rgb','trace','end','seed','bddl'):
            amended = copy.deepcopy(self.panel)
            amended[self.first]['expected'][name] = None
            with self.assertRaises(ValueError):
                a.subset(amended, self.full)

    def test_no_reuse_by_alias(self):
        for profile in a.native.source()['profiles'].values():
            jobs = e.index_keys(self.panel, profile['identity'])
            with self.assertRaises(ValueError):
                e.preview(self.panel, profile['identity'], list(jobs.values()))

    def test_unique_json(self):
        with self.assertRaises(ValueError):
            e.gate.load(b'{"policy": 1, "policy": 2}')
