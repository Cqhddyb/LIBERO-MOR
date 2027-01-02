from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit486 as independent
import recount486 as r
from recount486 import v


class Requests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eps = v.overlap.manifest()
        cls.plan = v.schedule(cls.eps)
        cls.card, _, cls.rows = r.external.unpack(r.decode((r.proof.ORIGINAL/'external_core.json').read_bytes()))
        cls.published = r.decode(r.OUTPUT.read_bytes())

    def test_published_and_independent(self):
        self.assertEqual(r.pin(r.build()), r.pin(self.published))
        independent.audit(self.published)
        for field in ('changed', 'delta'):
            fake = deepcopy(self.published)
            fake['native']['cogact']['ci95_counts'][field][0] += 1
            with self.assertRaises(ValueError):
                independent.audit(fake)

    def test_nc_never_a_pair(self):
        c = self.published['native']['intact_zero']
        self.assertIsNone(c['overall'])
        self.assertIsNone(c['ci95_counts']['both'])
        self.assertIn('NC', v.text(c))
        labels = dict.fromkeys(self.plan, True)
        card = dict(probes={v.CHANGE: dict(status='NC')}, card_sha256='0'*64)
        self.assertEqual(v.score(self.plan, card, labels, None)['original_strict'], 80)
        with self.assertRaises(ValueError):
            v.score(self.plan, card, labels, {})
        card['probes'][v.CHANGE]['status'] = 'evaluated'
        with self.assertRaises(ValueError):
            v.score(self.plan, card, labels, None)

    def test_foreign_goal_or_schedule(self):
        for k,bad in [('shortcut_goal_predicates', []), ('seed', -1), ('max_steps', 1), ('pair_group_id','wrong')]:
            eps = deepcopy(self.eps)
            next(x for x in eps if x['probe']==v.CHANGE)[k] = bad
            with self.assertRaises(ValueError):
                v.schedule(eps)
        self.assertEqual(len(self.plan), 80)
        self.assertEqual(sum(s in v.SELECT for _,_,s in self.plan.values()), 50)

    def test_projection_does_not_claim_clocks(self):
        out = v.from_verified(self.card, self.rows[::-1], projected=True)
        self.assertEqual(out, self.published['external_03'])
        self.assertIsNone(out['overall']['same_end'])
        self.assertIsNone(out['overall']['changed']['replans'])
        self.assertNotIn('Worker-reported', v.text(out))
        with self.assertRaises(ValueError):
            v.from_verified(self.card, self.rows)  # projected rows lack raw validation fields

    def test_complete_run_reader_synthetic_side_evidence(self):
        # Use verified event rows as a fixture; add artificial timing for the adapter path only.
        rows = deepcopy(self.rows)
        for x in rows:
            x['replan_latencies_ms'] = [0.001, 2.345]
            if x['probe'] == v.CHANGE:
                x['score']['shortcut_goal_maintained'] = x['score']['shortcut_strict']
        full = v.from_verified(self.card, rows)
        self.assertEqual(full['overall']['changed']['infer_us'], 2346*80)
        self.assertIn('Worker-reported', v.text(full))
        self.assertEqual(full['overall']['strict'], self.published['external_03']['overall']['strict'])
        y = next(x for x in rows if x['probe'] == v.CHANGE)
        y.pop('replan_latencies_ms')
        with self.assertRaises(ValueError):
            v.from_verified(self.card, rows)

    def test_reject_incomplete_or_smoke(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[0]]):
            with self.assertRaises(ValueError):
                v.from_verified(self.card, rows, projected=True)
        bad = deepcopy(self.card)
        bad['provenance']['split'] = 'smoke'
        with self.assertRaises(ValueError):
            v.from_verified(bad, self.rows, projected=True)

    def test_reject_mismatched_handover_and_tampered_metadata(self):
        x, y, _ = next(iter(self.plan.values()))
        m = {row['episode_id']:row for row in self.rows}
        a, b = m[x['episode_id']], m[y['episode_id']]
        for key, bad in [('handover_state_sha256','0'*64), ('instruction',x['instruction']),
                         ('executed_actions_sha256','1'*64), ('terminal_state_sha256',None)]:
            with self.assertRaises(ValueError):
                v.from_rows(x, y, a, dict(b, **{key: bad}), projected=True)
        for key, bad in [('relaxed',not b['score']['relaxed']), ('shortcut_strict',1)]:
            with self.assertRaises(ValueError):
                v.from_rows(x, y, a, dict(b, score=dict(b['score'], **{key:bad})), projected=True)

    def test_clock_units_and_rejection(self):
        self.assertEqual(v.timing({}), [None,None])
        self.assertEqual(v.timing(dict(replan_latencies_ms=[1.001,0.12,0])), [3,1121])
        for x in ([], [False], [0.0001], [float('nan')], [float('inf')], [-1]):
            with self.assertRaises(ValueError):
                v.timing(dict(replan_latencies_ms=x))
        for extra in ([True,False,1,None], [True,False,101,1], [False,False,1,1], [1,False,None,None]):
            with self.assertRaises(ValueError):
                v.attach(dict(strict=True), extra, 100)

    def test_old_goal_not_a_success_on_a(self):
        a = dict(strict=False)
        b = dict(strict=True, endpoint_contact=False)
        self.assertTrue(v.pair(a,b,True,False,False,True).old_on_b)  # both goals on B is legal
        for args in ((False,False,False,True), (True,True,True,True), (True,True,False,False),
                     (True,False,False,None), (True,0,False,False)):
            with self.assertRaises(ValueError):
                v.pair(a,b,*args)
        with self.assertRaises(ValueError):
            v.pair(a,dict(endpoint_contact=True),True,False,False,True)

    def test_stage_partition_not_additive_flags(self):
        base = dict(strict=False, lost=False, followed=False, strict20=False, strict20_then_lost=False,
                    endpoint_contact=False, relaxed=False, other_run3=False, replans=None, infer_us=None)
        a = dict(base, strict=True, relaxed=True, phase='strict')
        b = [dict(base, phase=k) for k in v.STAGES]
        b[-1].update(lost=True, followed=True, strict20=True, strict20_then_lost=True,
                     endpoint_contact=True, relaxed=True, other_run3=True)
        rows = [v.pair(a,x,True,None,None,False) for x in b]
        s = v.summarize(rows)
        self.assertEqual(s['strict']['a_only'], 5)
        self.assertEqual(s['ever']['both'], 1)
        self.assertEqual(s['both_relaxed'], 1)
        self.assertEqual(s['a_only_b_phase'], dict.fromkeys(v.STAGES,1))
        self.assertEqual(sum(s['a_only_flags'].values()), 2)

    def test_disjoint_slots_and_constant_intervals(self):
        labels = {g: ep['init_index'] == 0 for g,(ep,_,_) in self.plan.items()}
        pairs = {g: v.Pair({}, dict(strict=ep['init_index']==1), False,None,None) for g,(ep,_,_) in self.plan.items()}
        out = v.coverage(self.plan, labels, pairs)
        self.assertEqual(out['both_at_least_1_to_5'], [0]*5)
        self.assertEqual(len(out['disjoint_tasks']), 16)
        self.assertEqual(out['ci95_counts']['both'], [0,0])
        self.assertEqual(out['ci95_counts']['original'], [16,16])
        self.assertEqual(v.interval([[-1,1],[3]]), [1,5])
        self.assertEqual(v.interval([[0]*5,[1]*5,[2]*4,[-4]*2]), [5,5])

    def test_choice_is_not_success(self):
        a = dict(choice='requested_set', strict=True)
        b = dict(choice='other_or_multiple', strict=True)
        c = dict(choice='requested_set', strict=False)
        out = v.first_choice([v.Pair(a,x,False,None,None) for x in (a,b,c)])
        self.assertEqual(out['table']['requested_set']['requested_set'], 2)
        self.assertEqual(out['both_strict'], 2)
        self.assertEqual(out['both_requested_and_strict'], 1)
