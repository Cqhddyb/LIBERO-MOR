"""Core ordered-event sidecar, including the two real-weight smoke episodes."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import vla_diag_stages as s


def row():
    return json.loads((HERE / 'smoke/episodes.jsonl').read_bytes().splitlines()[0])


def run(folder):
    return subprocess.run([sys.executable, str(SCRIPTS / 'vla_diag.py'), 'stages', '--out', str(folder)],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)


class StageTest(unittest.TestCase):
    def test_published_pairs_read_only(self):
        for folder, real in ((HERE / 'smoke', True), (HERE.parent / 'codex-029-user-benchmark/smoke', False)):
            before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
            result = run(folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['card_sha256'], json.loads(before['card.json'])['card_sha256'])
            self.assertEqual(report['n'], 2)
            self.assertEqual(report['by_probe']['C3b_grasp_slip']['status'], 'untested')
            change = report['by_probe']['C2_rebind']
            if real:
                self.assertEqual(change['first_by_outcome']['requested_set'], {'strict_then_lost': 1})
                self.assertEqual(change['strict20_then_terminal_loss'], 1)
                self.assertEqual(change['goal_maintained_with_terminal_contact'], 1)
            else:
                self.assertIsNone(change['ordered_firsts']['bilateral3_given_touch']['rate'])
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()})

    def test_reject_modified_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'smoke'
            shutil.copytree(HERE / 'smoke', target)
            (target / 'card.json').write_text('{}')
            result = run(target)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b'Card mismatch', result.stderr)
            self.assertFalse(result.stdout)

    def test_goal_before_grasp_same_step_or_no_grasp(self):
        events = []
        for step in (7, 48, 83, 83):
            r = row()
            r['score']['goal_first'] = step
            if len(events) == 3:
                r['score'].update(grasp_first=None, touch_first=None)
                r['probe_events'].update(first_grasp_label='none', first_grasp_instance=None, first_grasp_step=None)
            events.append(s.observe(r))
        report = s.stages(events)
        self.assertEqual(report['ordered_firsts']['first_goal_after_bilateral3'], dict(k=1, n=3, rate=0.333333))
        self.assertEqual(report['strict']['k'], 4)
        self.assertEqual(report['strict_outside_order'], 3)
        for k in ('goal_before_bilateral3', 'goal_same_step_as_bilateral3', 'goal_without_bilateral3'):
            self.assertEqual(report[k], 1)

    def test_multitarget_and_ambiguous_grasp(self):
        r = row()
        r['primary_targets'].append('other')
        r['probe_events']['first_grasp_label'] = 'other'
        c = dict(provenance=dict(split='core'), card_sha256='test', probes={
            's0': dict(status='evaluated', n_episodes=1, k_strict=1), 'C2_rebind': dict(status='NC', n_episodes=0)})
        report = s.stage_report([r], c)
        self.assertEqual(report['by_probe']['C2_rebind'], dict(status='NC'))
        self.assertEqual(report['by_target_count']['multiple']['first_by_outcome']['other_or_multiple'], {'strict': 1})

    def test_missing_not_never(self):
        for field in ('grasp_first', 'goal_first', 'touch_first', 'strict_first'):
            r = row()
            del r['score'][field]
            with self.assertRaises(ValueError):
                s.observe(r)
        for key, bad in [('strict_first', 301), ('grasp_first', True), ('touch_first', 49), ('followed', False)]:
            r = row()
            r['score'][key] = bad
            with self.assertRaises(ValueError):
                s.observe(r)

    def test_slip_opportunities(self):
        def slip(trigger, confirmed, held, lifted):
            r = row()
            r['probe_events'].update(c3b_triggered=trigger, c3b_trigger_step=65 if trigger else None,
                                     c3b_confirmed_drop=confirmed, c3b_regrasp_after_drop=held,
                                     c3b_relift_after_drop=lifted)
            return r
        raw = [slip(False, False, False, False), slip(True, False, False, False),
               slip(True, True, False, False), slip(True, True, True, False), slip(True, True, True, True)]
        a = s.slip(raw)
        self.assertIsNone(s.slip(raw[:2])['regrasp_given_confirmed']['rate'])
        self.assertEqual(a['confirmed_strict_without_relift'], 2)
        self.assertEqual(a['relift_given_regrasp'], dict(k=1, n=2, rate=0.5))
        self.assertEqual(a['regrasp_given_confirmed']['n'], 3)
        with self.assertRaises(ValueError):
            s.slip([slip(True, False, True, False)])

    def test_undo_after_interruption_and_observation_cutoff(self):
        def case(t, undo, loop):
            r = row()
            r['probe_events'].update(c5b_sg1_reached=t is not None, c5b_trigger_step=t, c5b_sg1_undo=undo,
                                     c5b_recontact_loopback=loop, c5b_loopback_or_undo=undo or loop)
            return r
        a = s.interrupted([case(None, False, False), case(280, False, False), case(279, True, True)])
        self.assertEqual((a['not_reached'], a['reached_too_late'], a['observed_after_interrupt']), (1, 1, 1))
        self.assertEqual(a['strict_given_either'], dict(k=1, n=1, rate=1.0))
        with self.assertRaises(ValueError):
            s.interrupted([case(280, True, False)])
