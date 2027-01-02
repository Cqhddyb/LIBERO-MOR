import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence503 import rc


def example():
    specs = next(iter(rc.schedule(rc.overlap.manifest()).values()))
    rows = [dict(e, handover_state_sha256='a'*64, score=dict(horizon=e['max_steps'],
            goal_maintained=True, terminal_contact_steps={}, relaxed=True, other_run3=False)) for e in specs]
    rows[1]['probe_events'] = dict(c3a_trigger_step=49, c3a_triggered=True,
                                    c3a_applied_shift=[0.08, 0], c3a_regrasp_after_shift=True)
    rows[2]['probe_events'] = dict(c3b_trigger_step=90, c3b_triggered=True, c3b_confirmed_drop=True,
                                    c3b_regrasp_after_drop=True, c3b_relift_after_drop=False, c3b_reaction_steps=60)
    return specs, rows


class Inputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs, cls.rows = example()

    def test_boundary(self):
        self.assertEqual(rc.project(self.specs, self.rows),
                         [True, 49, [.08, 0], True, 60, *([[True, False]] * 3)])
        self.assertEqual(rc.recovery_at(165, 90, 60, 60), dict(full=True, hit=True, missed=False, censored=False))
        self.assertTrue(rc.recovery_at(165, 90, None, 60)['missed'])
        self.assertTrue(rc.recovery_at(164, 90, None, 60)['censored'])
        self.assertTrue(rc.recovery_at(164, 90, 59, 60)['hit'])
        self.assertFalse(rc.recovery_at(164, 90, 59, 60)['full'])
        self.assertTrue(rc.recovery_at(166, 90, 61, 60)['missed'])

    def test_invalid(self):
        for i, changes in [(1, dict(c3a_triggered=1)), (1, dict(c3a_trigger_step=None)),
                           (1, dict(c3a_applied_shift=[.08, False])), (1, dict(c3a_applied_shift=[.07,0])),
                           (2, dict(c3b_reaction_steps=None)), (2, dict(c3b_reaction_steps=-10)),
                           (2, dict(c3b_reaction_steps=True)), (2, dict(c3b_reaction_steps=600)),
                           (2, dict(c3b_trigger_step=3)), (2, dict(c3b_triggered=False)),
                           (2, dict(c3b_confirmed_drop=False)), (2, dict(c3b_regrasp_after_drop=False))]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                rows = copy.deepcopy(self.rows)
                rows[i]['probe_events'].update(changes)
                rc.project(self.specs, rows)

    def test_signed(self):
        for delay in (-9, -1, 0, 1):
            rows = copy.deepcopy(self.rows)
            rows[2]['probe_events']['c3b_reaction_steps'] = delay
            self.assertEqual(rc.project(self.specs, rows)[4], delay)

    def test_delay_not_granted(self):
        rows = copy.deepcopy(self.rows)
        rows[2]['probe_events'].update(c3b_trigger_step=rows[2]['max_steps']-2,
                                        c3b_regrasp_after_drop=False, c3b_reaction_steps=None)
        with self.assertRaises(ValueError):
            rc.project(self.specs, rows)
        rows[2]['probe_events']['c3b_confirmed_drop'] = False
        self.assertIsNone(rc.project(self.specs, rows)[4])

    def test_identity(self):
        for field, value in [('handover_state_sha256', 'b'*64), ('seed', -20), ('episode_id', 'wrong')]:
            with self.assertRaises(ValueError):
                rows = copy.deepcopy(self.rows)
                rows[1][field] = value
                rc.project(self.specs, rows)
        rows = copy.deepcopy(self.rows)
        rows[1]['score']['terminal_contact_steps'] = {self.specs[1]['primary_targets'][0]: 1}
        with self.assertRaises(ValueError):
            rc.project(self.specs, rows)
        with self.assertRaises(ValueError):
            rc.project(self.specs, rows[:2])

    def test_manifest(self):
        entries = rc.overlap.manifest()
        for field, value in [('goal_predicates', []), ('instruction', '?'), ('pair_group_id', 'other')]:
            changed = copy.deepcopy(entries)
            next(e for e in changed if e['probe']==rc.SLIP)[field] = value
            with self.assertRaises(ValueError):
                rc.schedule(changed)
