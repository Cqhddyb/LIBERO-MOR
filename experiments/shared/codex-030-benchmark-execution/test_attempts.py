"""Attempt boundaries are neither interchangeable across objects nor an endpoint gate."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import motion_projection as mp
from motion_trace import track
import vla_diag_attempts as a
from vla_diag_motion import target_summary


def trace(masks, moves=(4,), **kw):
    xyz = [(.06 * sum(t >= j for j in moves), 0., .04) for t in range(1, len(masks)+1)]
    target = track(masks, xyz, 0., [False]*len(masks), **kw)
    target_summary(target, len(masks))
    return target


def event(i, targets, *, probe='s0', slip=False):
    return dict(probe=probe, episode_id=str(i), primary_targets=list(range(len(targets))),
                motion=dict(targets=targets), probe_events=dict(first_grasp_label='none', first_grasp_step=None,
                first_grasp_instance=None, c3b_triggered=slip), score=dict(horizon=12, strict=False,
                strict_first=None, goal_maintained=False, terminal_contact_steps={}, goal_first=None,
                touch_first=None, grasp_first=None, followed=False, strict20=None, endpoint_strict_loss=None))


def card(probe, n):
    return dict(provenance=dict(split='synthetic', nc={}), card_sha256='a'*64,
                probes={probe: dict(status='evaluated', n_episodes=n)})


class Attempts(unittest.TestCase):
    def test_endings_are_exclusive_even_if_shift_precedes_another_grasp(self):
        for tail, shift, reason in [([0]*3, None, 'clear3'), ([0]+[3]*3, 5, 'shift_censored'),
                                    ([1]+[3]*3, None, 'regrasp_before_clear3'), ([3], None, 'held_to_horizon'),
                                    ([0,0], None, 'short_followup'), ([1,0,0], None, 'other_no_clear3')]:
            masks = [3]*4+tail
            ends, _ = a.classify(trace(masks, shift=shift), len(masks))
            self.assertEqual(ends, [(reason, False)])

    def test_clears_on_different_grasps_and_later_carry(self):
        later = [3]*4+[1]+[3]*4+[0]*3
        earlier = [3]*3+[0]*3+[3]*6
        self.assertEqual(a.classify(trace(later), 12)[1], 'later_different_attempt')
        self.assertEqual(a.classify(trace(earlier, (10,)), 12)[1], 'earlier_only')
        both = [3]*3+[0]*3+later
        self.assertEqual(a.classify(trace(both, (10,)), len(both))[1], 'later_different_attempt')
        self.assertEqual(a.classify(trace([3]*12), 12)[1], 'never_clear3')
        row = event(0, [trace(later, (4,9))])
        item = a.attempt_report(card('s0', 1), [row])['by_probe']['s0']
        self.assertEqual(item['carried_attempts']['all']['n'], 2)
        self.assertEqual(item['targets']['path_only_on_later_carry'], 1)
        self.assertEqual(item['targets']['outcomes']['same_attempt'], 1)
        self.assertEqual(item['episodes']['n'], 1)

    def test_no_cross_target_splicing_or_reweighting(self):
        held = trace([3]*12)
        clear = trace([3]*4+[0]*8, ())
        path = trace([3]*4+[0]*8)
        rows = [event(i, xs) for i, xs in enumerate(([clear,clear], [held,clear], [path,held], [path,path]))]
        result = a.attempt_report(card('s0', 4), rows)['by_probe']['s0']
        self.assertEqual(result['targets']['requested'], 8)
        self.assertEqual(result['targets']['transported'], 5)
        self.assertEqual(result['targets']['same_attempt'], dict(k=3, n=5, rate=.6))
        cross = result['episodes']['path_by_endpoint']
        self.assertEqual([cross[k]['never_strict'] for k in a.PATHS], [1]*4)

    def test_no_carry_nc_or_untested_is_not_a_failure(self):
        c = card('s0', 1)
        for status in ['NC','untested']:
            c['probes'][status] = dict(n_episodes=0, status=status)
        r = a.attempt_report(c, [event(0, [trace([0]*12)])])
        self.assertIsNone(r['by_probe']['s0']['targets']['same_attempt']['rate'])
        for status in ['NC','untested']:
            self.assertEqual(r['by_probe'][status], dict(status=status))
        self.assertIn('no opportunities', a.render(r))

    def test_forced_split_requires_real_trigger(self):
        name = 'C3b_grasp_slip'
        rows = [event(i, [trace([3]*4+[0]*8, slip=s)], probe=name, slip=s is not None)
                for i, s in enumerate((None,4))]
        d = a.attempt_report(card(name,2),rows)['by_probe'][name]['carried_attempts']
        self.assertEqual([d[k]['clear3']['k'] for k in ('all','forced_overlap','no_forced_overlap')], [2,1,1])
        rows[1]['probe_events']['c3b_triggered'] = False
        with self.assertRaisesRegex(ValueError, 'forced'):
            a.attempt_report(card(name,2),rows)

    def test_reject_incomplete_duplicate_bad_order_and_drift(self):
        rows = [event(i, [trace([3]*4+[0]*8)]) for i in range(2)]
        c = card('s0',2)
        for bad, msg in [([rows[0]], 'coverage'), ([rows[0]]*2, 'duplicate'),
                         ([rows[0],{}], 'Partial'), ([rows[0],dict(rows[1],probe='x')], 'Unknown')]:
            with self.assertRaisesRegex(ValueError, msg):
                a.attempt_report(c,bad)
        original = mp.motion_report(rows,c)['by_probe']['s0']
        for key, msg in [('requested_targets','target count'),('episodes','endpoint')]:
            changed = deepcopy(original)
            changed[key]['n'] += 1
            with self.assertRaisesRegex(ValueError, msg):
                a.summarize(rows,changed)
        rows[0]['motion']['targets'][0]['attempts'][0]['clear3'] = 6
        with self.assertRaisesRegex(ValueError, 'Three clear'):
            a.attempt_report(c,rows)

    def test_smoke_cli_projection_and_legacy_abstention(self):
        for folder in ('smoke','motion_smoke'):
            root = HERE/folder
            cli = [sys.executable, str(HERE.parents[2]/'scripts/vla_diag.py'), 'attempts', '--out', str(root)]
            report = json.loads(subprocess.check_output(cli))
            self.assertEqual(report, a.attempt_report(*mp.verified(root)))
            self.assertEqual(subprocess.check_output(cli+['--markdown'],text=True), a.render(report))
            if folder == 'smoke':
                self.assertEqual(report['status'], 'not_observed')
                self.assertIsNone(report['by_probe'])
                continue
            view,rows = mp.unpack(mp.project(root,'repeat'),'repeat')
            self.assertEqual(report, a.attempt_report(view['card'], rows))
            clean = report['by_probe']['s0']
            self.assertEqual(clean['targets']['outcomes']['later_different_attempt'], 1)
            self.assertEqual(clean['episodes']['path_by_endpoint']['transport_no_path']['terminal'], 1)
            rebound = report['by_probe']['C2_rebind']
            self.assertEqual(rebound['episodes']['path_by_endpoint']['all_targets']['lost'], 1)
