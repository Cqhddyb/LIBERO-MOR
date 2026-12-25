from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import motion_projection as mp
import attempt_change_witness as witness
import vla_diag_attempt_changes as paired
from test_attempts import event, trace


class MatchedAttempts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.smoke = mp.verified(HERE/'motion_smoke')
        cls.policies = json.loads((HERE/'policy_changes.json').read_bytes())['policies']
        cls.inputs = {}
        for k, doc in cls.policies.items():
            reports, rows = mp.unpack(doc, k)
            cls.inputs[k] = reports['card'], rows

    def test_all_six_levels_and_attempt_boundaries(self):
        held = trace([3]*12, ())
        grasp = deepcopy(held)
        grasp['attempts'][0]['lift'] = None
        separate = trace([3]*4+[1]+[3]*4+[0]*3)
        later = trace([3]*4+[1]+[3]*4+[0]*3, (4,9))
        stages = [trace([0]*12), trace([1]*12), grasp, held, separate, later]
        for i, target in enumerate(stages):
            self.assertEqual(paired.level(event(0,[target])),i)
            self.assertEqual(paired.level(event(0,[target,later])),i)
            self.assertEqual(paired.level(event(0,[later,target])),i)
        # The six levels crossed in both directions, with all four strict outcomes.
        pairs = []
        for left, right in paired.OUTCOMES:
            for a in stages:
                for b in stages:
                    old, new = event(0,[a]), event(0,[b])
                    old['score']['strict'], new['score']['strict'] = left, right
                    pairs.append((old,new))
        for group in paired.cells(pairs).values():
            self.assertEqual(group['n'],36)
            self.assertEqual(group['lost_grasp']['k'],8)
            self.assertEqual(group['missing_grasp_after']['k'],12)
            self.assertEqual(group['paths_both']['k'],1)
            self.assertTrue(all(x == 1 for row in group['before_by_after'].values() for x in row.values()))

    def test_no_motion_no_inference_and_smoke_cli(self):
        cmd = [sys.executable, str(HERE.parents[2]/'scripts/vla_diag.py'),'attempts',
               '--out',str(HERE/'motion_smoke'),'--before']
        raw = json.loads(subprocess.check_output(cmd+[str(HERE/'smoke')]))
        self.assertEqual(raw['status'],'not_observed')
        self.assertIsNone(raw['by_probe'])
        self.assertIn('Motion before: not_observed. After: observed.',paired.render(raw))
        same = paired.report(self.smoke,self.smoke)
        self.assertEqual(json.loads(subprocess.check_output(cmd+[str(HERE/'motion_smoke')])),same)
        self.assertEqual(subprocess.check_output(cmd+[str(HERE/'motion_smoke'),'--markdown'],text=True),
                         paired.render(same))
        clean = same['by_probe']['s0']['all']
        self.assertEqual(clean['kept']['before_by_after']['transport']['transport'],1)
        self.assertIsNone(clean['lost']['lost_grasp']['rate'])
        rebound = same['by_probe']['C2_rebind']['all']['neither']
        self.assertEqual(rebound['paths_both']['k'],1)
        self.assertEqual(rebound['strict_then_lost_after']['k'],1)
        self.assertNotIn('all',same['by_probe']['C3a_displacement'])

    def test_excluded_probe_not_counted_as_failure(self):
        c, rows = deepcopy(self.smoke)
        c['probes']['C2_rebind'] = dict(status='NC', n_episodes=0)
        subset = c,[r for r in rows if r['probe']=='s0']
        d = paired.report(self.smoke,subset)
        self.assertEqual(d['common'],1)
        self.assertEqual(d['by_probe']['C2_rebind'],dict(before_status='evaluated',after_status='NC',common=0))

    def test_refuse_mismatches_and_partial_panels(self):
        for key, value in [('primary_targets',['other']), ('init_index',77), ('pair_group_id','wrong'),
                           ('task_uid','wrong'), ('handover_state_sha256','a'*64)]:
            bad = deepcopy(self.smoke)
            bad[1][0][key] = value
            with self.assertRaisesRegex(ValueError,'Mismatched|Handover',msg=key):
                paired.report(self.smoke,bad)
        for kind in ('horizon','duplicate','partial','missing'):
            c, rows = deepcopy(self.smoke)
            if kind=='horizon': rows[0]['score']['horizon'] += 1
            if kind=='duplicate': rows.append(rows[0])
            if kind=='partial': rows[0].pop('motion')
            if kind=='missing': rows.pop()
            with self.assertRaises(ValueError,msg=kind):
                paired.report(self.smoke,(c,rows))

    def test_published_transitions_and_independent_recount(self):
        for (old,new), expected in zip(mp.panel.PAIRS, [(52,47,42,5,0), (50,46,41,5,0), (0,0,0,0,2)], strict=True):
            card, rows = self.inputs[new]
            out = paired.report(self.inputs[old],(card,rows[::-1]))
            self.assertEqual(witness.check(self.policies[old],self.policies[new],out),mp.sha(out))
            clean = out['by_probe']['s0']
            lost = clean['all']['lost']
            self.assertEqual((lost['n'],lost['lost_grasp']['k'],clean['single']['lost']['lost_grasp']['k'],
                              clean['multiple']['lost']['lost_grasp']['k'],clean['all']['gained']['n']),expected)
            self.assertEqual(lost['missing_grasp_after'],lost['lost_grasp'])
            self.assertEqual(lost['paths_both']['k'],0)
            self.assertEqual(lost['strict_then_lost_after']['k'],0)
            stage_row = {('zero','A0D0'):'lost | 52 | 36 | 11 | 1 | 0 | 4 | 0',
                         ('zero','A0D1'):'lost | 50 | 30 | 16 | 2 | 0 | 2 | 0',
                         ('A0D0','A0D1'):'gained | 2 | 0 | 0 | 0 | 0 | 2 | 0'}
            self.assertIn('| s0 | all | '+stage_row[old,new]+' |',paired.render(out))
            lost['before_by_after']['transport']['touch'] += 1
            with self.assertRaisesRegex(ValueError,'motion transition'):
                witness.check(self.policies[old],self.policies[new],out)

    def test_margin_checks_distinguish_endpoint_and_path(self):
        card, rows = self.smoke
        attempts = paired.attempt_report(card,rows)['by_probe']['s0']
        diff = mp.compare_panels(self.smoke,self.smoke)['by_probe']['s0']
        block = paired.report(self.smoke,self.smoke)['by_probe']['s0']['all']
        for key, msg in [('n','strict'),('path','path'),('loss','window')]:
            bad = deepcopy(block)
            if key=='n': bad['kept']['n'] += 1
            if key=='path': bad['kept']['before_by_after']['carried_clear']['transport'] += 1
            if key=='loss': bad['lost']['strict_then_lost_after']['k'] += 1
            with self.assertRaisesRegex(ValueError,msg):
                paired.check_margins(bad,diff,attempts,attempts)
