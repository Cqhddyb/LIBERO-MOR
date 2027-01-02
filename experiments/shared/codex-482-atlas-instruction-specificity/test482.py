"""Small synthetic controls plus negative tests with bound native receipts."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive482 import source, spec, pin


def group(*choices):
    return {g: spec.Window(g, frozenset(choices), frozenset(), frozenset(choices), g in choices)
            for g, choices in zip(spec.ATOMS, choices, strict=True)}


def example():
    e = dict(window=['1'*10, '2'*10, '3'*10, '3'*9+'0'],
             predicates=dict(ap=True, ar=False, bp=True, br=False),
             supported=dict(ap=False, ar=False, bp=True, br=False))
    t = dict(horizon=280, goal_maintained=True, terminal_contact_steps={}, strict=True,
             strict_first=120, endpoint_strict_loss=False)
    return e, t


class TestPair(unittest.TestCase):
    def test_equal_sr(self):
        # Destination-only policy and target-only policy each complete two of four.
        a = spec.summarize([group(['ap'], ['ar'], ['ap'], ['ar'])])
        b = spec.summarize([group(['ap'], ['ap'], ['bp'], ['bp'])])
        self.assertEqual(a['strict']['requested'], 2)
        self.assertEqual(a['strict']['requested'], b['strict']['requested'])
        for one, two in ((a, b), (b, a)):
            self.assertEqual(one['pairs']['target']['response']['follows'],
                             two['pairs']['destination']['response']['follows'])
        self.assertEqual(a['pairs']['target']['response']['fixed_left'], 2)
        self.assertEqual(a['pairs']['destination']['response']['follows'], 1)
        self.assertEqual(a['pairs']['destination']['response']['unresolved'], 1)

    def test_reverse(self):
        card = spec.summarize([group(['bp'], ['br'], ['ap'], ['ar'])])
        self.assertEqual(card['pairs']['target']['response']['reversed'], 2)
        self.assertEqual(card['strict']['target'], 4)
        self.assertEqual(card['uniform_assignment']['rate'], 0.25)

    def test_multiple_hit_not_credited(self):
        q = group(*([list(spec.ATOMS)]*4))
        card = spec.summarize([q])
        self.assertEqual(card['strict']['requested'], 4)
        for a in card['pairs'].values():
            self.assertEqual(a['response']['multiple'], 2)
            self.assertEqual(a['both_pass'], 2)
            self.assertEqual(a['response']['follows'], 0)
            self.assertIsNone(a['follows_given_resolved']['rate'])

    def test_conflict_elsewhere(self):
        card = spec.summarize([group(['ap', 'br'], ['ap', 'br'], ['bp'], [])])
        self.assertEqual(card['failures']['never']['multiple_others'], 1)
        self.assertEqual(card['pairs']['target']['response']['follows'], 1)
        self.assertEqual(card['pairs']['target']['exclusive_all_four'], 0)

    def test_incomplete(self):
        q = group(*[[]]*4)
        del q['bp']
        with self.assertRaises(ValueError):
            spec.summarize([q])

    def test_bits_and_contact(self):
        e, t = example()
        win = spec.decode('ap', e, t)
        self.assertEqual(win.strict, {'ap', 'bp'})
        self.assertEqual(win.supported, {'bp'})
        t.update(strict=False, terminal_contact_steps={'plate_1':1}, endpoint_strict_loss=True)
        lost = spec.decode('ap', e, t)
        self.assertFalse(lost.strict)
        self.assertEqual(spec.failure(lost), 'predicate_with_contact')
        self.assertTrue(lost.confirmed)

    def test_malformed(self):
        for code in ('3'*9, '3'*9+'4', '2'*10):
            e, t = example()
            e['window'][0] = code
            with self.assertRaises(ValueError):
                spec.decode('ap', e, t)
        e, t = example()
        t['terminal_contact_steps'] = {'t': True}
        with self.assertRaises(ValueError):
            spec.decode('ap', e, t)


class TestBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan, events = source.inputs()
        first = next(source.singles())
        peer, rid = next((k, e['request']) for k, seq in events['observations'].items()
                         for e in seq if e['key'] == first['key'])
        start = next(r['start_id'] for r in plan['requests'] if r['request_id'] == rid)
        trials = [r for r in plan['requests'] if r['start_id'] == start and len(r['predicates']) == 1]
        cls.plan = dict(plan, requests=trials, peers={peer: plan['peers'][peer]})
        subset = [e for e in events['observations'][peer] if e['request'] in {r['request_id'] for r in trials}]
        cls.log = dict(plan=pin(cls.plan), observations={peer: subset})
        keys = {e['key'] for e in subset}
        cls.raw = [row for row in source.singles() if row['key'] in keys]

    def test_exact_group(self):
        d = spec.score(self.plan, pin(self.plan), self.log, pin(self.log), self.raw[::-1])
        self.assertEqual(next(iter(d['peers'].values()))['full']['requests'], 4)

    def test_evidence(self):
        bad = [dict(self.raw[0], goal='oops'), *self.raw[1:]]
        for rows in (bad, self.raw[1:], self.raw+[self.raw[0]]):
            with self.assertRaises(ValueError):
                spec.score(self.plan, pin(self.plan), self.log, pin(self.log), rows)
        with self.assertRaises(ValueError):
            spec.score(self.plan, pin(self.plan), self.log, '0'*64, self.raw)

    def test_relabel(self):
        roster = {r['request_id']: r for r in self.plan['requests']}
        first = next(iter(roster))
        roster[first] = dict(roster[first], prompt='put the other object on the plate')
        with self.assertRaises(ValueError):
            spec.design(roster)


if __name__ == '__main__':
    unittest.main()
