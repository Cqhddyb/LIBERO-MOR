"""Public-ledger checks and synthetic alternatives. No requests are sent."""
from collections import Counter
from copy import deepcopy
import csv
from io import StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_route_consequences as v


class TestConsequences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = v.read(v.LEDGER)
        cls.entries = v.roster()
        cls.intents, cls.rows = v.intent.external(cls.ledger, v.PLAN, v.SEAL)
        cls.pairs = v.branches()

    def test_public_example_and_csv(self):
        with patch.object(v, 'branches', return_value=self.pairs):
            doc, rows = v.audit(self.ledger, v.PLAN, v.SEAL)
        self.assertEqual(doc['intent_digest'], '65a82e3d24fd6ad72ca6277ce1c3073bfe86f55cd352d08d541fd293994260ea')
        data = v.artifacts(doc, rows)
        records = list(csv.DictReader(StringIO(data['requests.csv'].decode())))
        self.assertEqual(len({x['key'] for x in records}), 192)
        self.assertEqual(Counter(x['source'] for x in records), Counter({p['source']: 4 for p in self.pairs.values()}))
        for a in ('visual', 'sensor'):
            part = [r for r in records if r['access'] == a]
            matched = [r for r in part if r['arm'] == r['intent']]
            opposite = [r for r in part if r['arm'] != r['intent']]
            self.assertEqual((len(matched), len(opposite)), (48, 48))
            for r in opposite:
                self.assertTrue(all(not r[k] for k in ('keep', 'redirect', 'strict', 'effect', 'prefix', 'opportunity', 'low_impact')))
            for r in matched:
                self.assertEqual(r['strict'], r[r['tool']])
                self.assertEqual(r['low_impact'], r[r['tool'] + '_low'])
            all_rows = doc['routes'][a]['all']
            self.assertEqual(all_rows['strict_passes'], 23)
            self.assertEqual(all_rows['effects']['rescued'], 12)
            self.assertEqual(all_rows['effects']['harmed'], 25)
            self.assertEqual(all_rows['net_vs_keep'], -13)
        self.assertEqual(doc['visual_to_sensor'], dict(gained=1, lost=1, retained=22, neither=24, unselected=0))

    def test_only_compatible_intents_have_continuations(self):
        rows = v.join(self.rows, self.entries, self.pairs)
        with self.assertRaises(ValueError):
            v.summarize(rows)
        with self.assertRaises(ValueError):
            v.compare([r for r in rows if r['scope'] == 'opposite_intent' and r['access'] == 'visual'],
                      [r for r in rows if r['scope'] == 'matched' and r['access'] == 'sensor'])

    def test_no_fallback_on_invalid_tool(self):
        edited = deepcopy(self.rows)
        for r in edited:
            if r['access'] == 'visual' and r['arm_matches']:
                r.update(tool=None, correct=False)
        rows = v.join(edited, self.entries, self.pairs)
        left, right = [[r for r in rows if r['access'] == a and r['arm_matches']] for a in v.task.ACCESS]
        result = v.summarize(left)
        self.assertIsNone(result['net_vs_keep'])
        self.assertEqual((result['selected'], result['effects']['unselected']), (0, 48))
        self.assertEqual(v.compare(left, right)['unselected'], 48)
        self.assertTrue(all(r['strict'] is None and r['low_impact'] is None for r in left))

    def test_controls_are_distinct(self):
        for strategy, passed in [('keep', 36), ('redirect', 21), ('movement_rule', 47)]:
            data = deepcopy(self.rows)
            for r in data:
                r['tool'] = r['expected'] if strategy == 'movement_rule' else strategy
                r['correct'] = r['tool'] == r['expected']
            rows = v.join(data, self.entries, self.pairs)
            result = v.summarize([r for r in rows if r['arm_matches'] and r['access'] == 'visual'])
            self.assertEqual(result['strict_passes'], passed)
            self.assertEqual(result['controls'][strategy], passed)
            self.assertEqual(result['controls']['hindsight_upper'], 48)
            if strategy == 'movement_rule':
                self.assertEqual(result['rule_right_strict_failure'], 1)
                self.assertEqual(result['rule_wrong_strict_pass'], 0)

    def test_deny_edited_physics_sources_and_roles(self):
        for name, replacement in [('source', '0'*64), ('images', ['0'*64]*2)]:
            bad = deepcopy(self.pairs)
            next(iter(bad.values()))[name] = replacement
            with self.assertRaises(ValueError):
                v.join(self.rows, self.entries, bad)
        bad.popitem()
        with self.assertRaises(ValueError):
            v.join(self.rows, self.entries, bad)
        with self.assertRaises(ValueError):
            v.join(self.rows[::-1], self.entries, self.pairs)
        with patch.object(v.old.ref, 'collect', return_value={'gate': True, 'groups': []}):
            with self.assertRaises(ValueError):
                v.branches()

    def test_ledger_is_not_a_score_submission(self):
        for records in (self.ledger['records'][:-1], self.ledger['records'][::-1], self.ledger['records'][:1]*192):
            bad = dict(self.ledger, records=records)
            with self.assertRaises(ValueError):
                v.audit(bad, v.PLAN, v.pin(bad))
        bad = deepcopy(self.ledger)
        row = bad['records'][0]
        row['turn']['wait_ns'] = 0
        row['receipt'] = v.pin([row['key'], row['turn']])
        with self.assertRaises(ValueError):
            v.audit(bad, v.PLAN, v.pin(bad))
        with self.assertRaises(ValueError):
            v.audit(self.ledger, v.PLAN, 'f'*64)


if __name__ == '__main__':
    unittest.main()
