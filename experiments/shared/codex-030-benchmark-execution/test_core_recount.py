from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core_recount as independent
import external_projection as production


def fake():
    meta = dict(json.loads((HERE/'smoke/run.json').read_bytes()), split='core')
    rows = []
    for i, ep in enumerate(independent.manifest()):
        p, init = ep['probe'], ep['init_index']
        success = init == 0 or (p != 's0' and init == 1)
        h = ep['max_steps']
        step = h - 20 if success or init == 2 else h - 19 if init == 3 else None
        # Only starts 0, 1 (non-clean) and 2 have follow-up. The strict20 pass at 2 is lost.
        r = [i, success, success, init == 2, 1, 3, 10, step, success, {},
             init != 1 if step == h - 20 else None, 'target', ep['primary_targets'][0], 3]
        if p == 'C2_rebind':
            r.append(False)
        if p == independent.SLIP:
            r += [4 if init < 4 else None, init < 3, init < 2, init == 1]
        if p == 'C5b_subgoal_interrupt':
            r += [None, False, False]
        rows.append(r)
    rows.reverse()
    return dict(run=meta, schema=production.SCHEMA, fields=production.fields(), exact_cpu=len(rows), rows=rows,
                ordered_rows_sha256=hashlib.sha256(independent.canonical(rows)).hexdigest())


class Recount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = fake()

    def test_public_column_arithmetic(self):
        data = independent.count(self.doc)
        self.assertEqual(data['diagnostics']['tasks_at_least_1_to_5'], [20, 0, 0, 0, 0])
        self.assertEqual(data['diagnostics']['binding']['all']['signatures'], {'ABAB': 25})
        self.assertEqual(data['diagnostics']['binding']['both_original_strict']['swapped_trials'], 10)
        self.assertEqual(data['diagnostics']['paired_vs_s0']['C2_rebind'], dict(both=16, gained=16, lost=0, neither=48))
        s = data['stages']['s0']
        self.assertEqual(s['strict20_given_followed'], dict(k=40, n=40, rate=1.0))
        self.assertEqual(s['strict20_then_terminal_loss'], 20)
        self.assertEqual(s['strict_streak_then_terminal_loss'], 40)
        d = data['stages'][independent.SLIP]['recovery']
        self.assertEqual(d['confirmed_strict_without_relift'], 8)
        self.assertEqual(d['strict_given_relift'], dict(k=8, n=8, rate=1.0))
        self.assertIsNone(independent.fraction({1}, set())['rate'])

    def test_two_implementations_and_corrupted_aggregate(self):
        spec, eps = production.header(self.doc['run'])
        rows = [production.restore(r[1:], eps[r[0]]) for r in self.doc['rows']]
        card = production.v.assemble_card(rows, self.doc['run'], spec)
        stages = production.stage_report(rows, card)
        self.assertEqual(len(independent.check(self.doc, card, stages)), 64)
        stages['by_probe']['s0']['strict20_then_terminal_loss'] += 1
        with self.assertRaisesRegex(ValueError, 's0.strict20_then_terminal_loss'):
            independent.check(self.doc, card, stages)

    def test_fail_closed(self):
        for mode in ('duplicate', 'incomplete', 'censoring', 'wrong panel', 'drop chain'):
            d = deepcopy(self.doc)
            if mode == 'duplicate':
                d['rows'][0] = d['rows'][1]
            elif mode == 'incomplete':
                d['rows'].pop()
            elif mode == 'censoring':
                next(r for r in d['rows'] if r[10] is None)[10] = False
            elif mode == 'wrong panel':
                d['run']['nc'] = {'C2_rebind': 80}
            else:
                next(r for r in d['rows'] if len(r) == 18 and not r[-2])[-1] = True
            d['ordered_rows_sha256'] = hashlib.sha256(independent.canonical(d['rows'])).hexdigest()
            with self.assertRaisesRegex(ValueError, mode):
                independent.count(d)
