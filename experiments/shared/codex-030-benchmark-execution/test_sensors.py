"""Within-policy C4 contrasts, censored follow-up and opt-in same-object paths."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import external_projection as projection
from test_core_recount import fake
import vla_diag_sensors as sensor
from motion_trace import track


def grid():
    doc = fake()
    spec, eps = projection.header(doc['run'])
    rows = [projection.restore(r[1:], eps[r[0]]) for r in doc['rows']]
    for r in rows:
        r['handover_state_sha256'] = hashlib.sha256(r['pair_group_id'].encode()).hexdigest()
    return projection.v.assemble_card(rows, doc['run'], spec), rows


def motion(masks, xy):
    return track(masks, [(x, 0, .04) for x in xy], 0., [False]*len(masks))


class MatchedSensorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card, cls.rows = grid()

    def test_smoke_no_phantom_sensor_scores(self):
        for folder in ('smoke', 'motion_smoke'):
            args = [sys.executable, str(HERE.parents[2]/'scripts/vla_diag.py'), 'sensors', '--out', str(HERE/folder)]
            d = json.loads(subprocess.check_output(args))
            for v in d['contrasts'].values():
                self.assertEqual(v['status'], 'untested')
                self.assertNotIn('all', v)
            self.assertEqual(subprocess.check_output(args+['--markdown'], text=True), sensor.render(d))

    def test_permuted_complete_fixture_and_control_distinction(self):
        report = sensor.sensor_report(self.card, self.rows)
        self.assertEqual(report, sensor.sensor_report(self.card, self.rows[::-1]))
        a, b, c = report['contrasts'].values()
        self.assertEqual(a['all']['strict']['both'], 16)
        self.assertEqual(a['all']['strict']['after_only'], 0)
        self.assertEqual(b['all']['strict']['after_only'], 8)
        self.assertEqual(c['all']['state_table']['never']['terminal'], 8)
        self.assertEqual(len(c['by_task']), 8)
        self.assertTrue(all(r['n'] == 5 for r in c['by_task'].values()))
        self.assertIsNone(c['all']['motion'])
        self.assertEqual(c['all']['retained_given_both_strict20']['n'], 16)
        self.assertEqual(c['all']['followup_intervention']['strict20_given_followed']['n'], 24)
        self.assertIn('Motion not observed.', sensor.render(report))

    def test_nc_has_no_denominator(self):
        card = deepcopy(self.card)
        omit = {sensor.CONTRASTS[k][1] for k in ('C4b', 'C4c')}
        for key in omit:
            card['probes'][key] = dict(status='NC', n_episodes=0)
        d = sensor.sensor_report(card, [r for r in self.rows if r['probe'] not in omit])
        for k in ('C4b', 'C4c'):
            self.assertEqual(d['contrasts'][k]['status'], 'NC')
            self.assertNotIn('all', d['contrasts'][k])

    def test_lost_not_never_and_different_followup_sets(self):
        def at(init):
            return next(r for r in self.rows if r['probe'] == 's0' and r['init_index'] == init)
        success, lost, never = at(0), at(2), at(4)
        data = sensor.summarize([(lost, success), (success, never), (never, lost)], False)
        self.assertEqual(data['strict']['delta'], 0)
        self.assertEqual(data['state_table']['lost']['terminal'], 1)
        self.assertEqual(data['state_table']['terminal']['never'], 1)
        self.assertEqual(data['retained_given_both_strict20']['after_only'], 1)
        self.assertEqual(data['retained_given_both_strict20']['n'], 1)
        empty = sensor.summarize([(success, never)], False)
        self.assertIsNone(empty['retained_given_both_strict20']['delta'])
        self.assertIsNone(empty['followup_intervention']['lost_given_strict20']['rate'])

    def test_motion_target_pairing_and_broken_attempt(self):
        complete = motion([3]*4+[0]*3, [0]*3+[.06]*4)
        broken = motion([3]*4+[0]*2+[3]*3+[0]*3, [0]*3+[.06]*9)
        still = motion([0]*7, [0]*7)
        def entry(x, y):
            return dict(primary_targets=['a','b'], score=dict(strict=True, horizon=12), motion=dict(targets=[x, y]))
        left = entry(complete, still)
        right = entry(broken, complete)
        d = sensor.movement([(left, right)])
        t = d['requested_targets']
        self.assertEqual(t['transport']['n'], 2)
        self.assertEqual(t['transport']['both'], 1)
        self.assertEqual(t['transport_and_clear3']['both'], 0)
        self.assertEqual(t['clear3_path_given_both_transport']['before_only'], 1)
        self.assertEqual(d['episodes']['all_paths_and_terminal']['neither'], 1)
        with self.assertRaisesRegex(ValueError, 'identity'):
            sensor.movement([(left, dict(right, primary_targets=['b','a']))])
        with self.assertRaisesRegex(ValueError, 'mechanical'):
            broken['attempts'][0]['forced_overlap'] = True
            sensor.movement([(left, right)])

    def test_incomplete_wrong_handover_or_mixed_inputs_fail(self):
        index = next(i for i, r in enumerate(self.rows) if r['probe']=='C4a_exo_target_occl')
        item = self.rows[index]
        for change, message in ((dict(seed=0), 'request'), (dict(handover_state_sha256='a'*64), 'Handover'),
                                (dict(instruction='other'), 'request'), (dict(motion={}), 'Partial motion')):
            test = self.rows.copy()
            test[index] = dict(item, **change)
            with self.assertRaisesRegex(ValueError, message):
                sensor.sensor_report(self.card, test)
        for rows, message in ((self.rows+[item], 'Duplicate'), (self.rows[:index]+self.rows[index+1:], 'coverage')):
            with self.assertRaisesRegex(ValueError, message):
                sensor.sensor_report(self.card, rows)
        card = deepcopy(self.card)
        card['probes'][item['probe']]['paired_delta_vs_matched_bg_ctrl'] = -1
        with self.assertRaisesRegex(ValueError, 'disagrees'):
            sensor.sensor_report(card, self.rows)

    def test_full_motion_supplement_without_phantom_opportunities(self):
        rows = deepcopy(self.rows)
        for row in rows:
            row['motion'] = dict(targets=[dict(touch=None, attempts=[]) for _ in row['primary_targets']])
        d = sensor.sensor_report(self.card, rows)
        for item in d['contrasts'].values():
            paths = item['all']['motion']
            self.assertEqual(paths['episodes']['all_targets_with_path']['neither'], 40)
            self.assertIsNone(paths['requested_targets']['clear3_path_given_both_transport']['before']['rate'])
        self.assertIn('Path if both transported | no opportunities', sensor.render(d))

    def test_public_example_against_raw_column_transitions(self):
        # Independent of observe(), event(), the path summaries, and the production card builder.
        from core_recount import index
        columns = index(json.loads((HERE/'external_core.json').read_bytes()))
        cmd = [sys.executable, str(HERE/'external_projection.py'), '--report']
        d = json.loads(subprocess.check_output(cmd + ['sensors']))
        text = subprocess.check_output(cmd + ['sensors-markdown'], text=True)
        self.assertEqual(text, (HERE/'external_sensors.md').read_text(encoding='utf8'))
        self.assertEqual(text, sensor.render(d))
        for tag, section in d['contrasts'].items():
            control = columns[section['control']]
            intervention = columns[section['intervention']]
            for name, totals in [(None, section['all']), *section['by_task'].items()]:
                keys = {k for k in intervention if name is None or k[0] == name}
                self.assertEqual(len(keys), 5 if name else 40)
                def statuses(group):
                    wins = {k for k in keys if group[k]['strict']}
                    ever = {k for k in keys if group[k]['strict_first'] is not None}
                    return dict(never=keys-ever, lost=ever-wins, terminal=wins)
                left, right = statuses(control), statuses(intervention)
                expected = {a: {b:len(x & y) for b,y in right.items()} for a,x in left.items()}
                self.assertEqual(totals['state_table'], expected)
                common = {k for k in keys if control[k]['strict20'] and intervention[k]['strict20']}
                pair = totals['retained_given_both_strict20']
                self.assertEqual(pair['n'], len(common))
                self.assertEqual(pair['after_only'], len(common & left['lost'] & right['terminal']))
                self.assertEqual(pair['before_only'], len(common & left['terminal'] & right['lost']))
        ext = d['contrasts']['C4a']['all']
        self.assertEqual(ext['intervention_minus_control_counts'],
                         dict(ever_strict=2, loss_after_strict_all=6, strict=-4))
        self.assertEqual(ext['retained_given_both_strict20']['n'], 11)
        self.assertIsNone(d['contrasts']['C4b']['all']['retained_given_both_strict20']['delta'])
        self.assertEqual(d['contrasts']['C4c']['all']['strict']['both'], 14)
