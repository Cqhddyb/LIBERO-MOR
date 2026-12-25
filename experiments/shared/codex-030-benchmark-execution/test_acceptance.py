import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import acceptance as a


class PublicChecks(unittest.TestCase):
    def test_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'artifact.json'
            pin = hashlib.sha256(b'{}').hexdigest()
            self.assertIsNone(a.read_pin(p,None))
            with self.assertRaisesRegex(ValueError,'Missing published'):
                a.read_pin(p,pin)
            p.write_bytes(b'{}')
            self.assertEqual(a.read_pin(p,pin),{})
            with self.assertRaisesRegex(ValueError,'Unregistered'):
                a.read_pin(p,None)
            p.write_bytes(b'null')
            with self.assertRaisesRegex(ValueError,'Changed'):
                a.read_pin(p,pin)
            with self.assertRaisesRegex(ValueError,'Invalid'):
                a.read_pin(p,hashlib.sha256(b'null').hexdigest())
        with self.assertRaisesRegex(ValueError,'requires the original'):
            a.supplemental('05d',{},None)

    def test_published_factor_card_must_match_the_recalculation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'factor_card.md'
            summary = dict(card_sha256=hashlib.sha256(b'checked\n').hexdigest())
            a.check_factor_card(p, None)
            with self.assertRaisesRegex(ValueError, 'Missing calibration'):
                a.check_factor_card(p, summary)
            p.write_bytes(b'checked\r\n')
            a.check_factor_card(p, summary)
            with self.assertRaisesRegex(ValueError, 'Unregistered calibration'):
                a.check_factor_card(p, None)
            p.write_bytes(b'changed\n')
            with self.assertRaisesRegex(ValueError, 'Markdown differs'):
                a.check_factor_card(p, summary)

    def test_public_summary_and_strict_exit(self):
        script = [sys.executable,str(HERE/'acceptance.py'),'--json']
        doc = json.loads(subprocess.check_output(script+['--available']))
        pending = [tag for tag,(_,pin) in a.PROJECTIONS.items() if pin is None]
        self.assertEqual(doc['unpublished'],pending)
        self.assertEqual(doc['all_public_checks_present'],not pending)
        self.assertFalse(doc['physics_repeated'] or doc['official'])
        panels = doc['public_checks']
        self.assertEqual(panels['stage8b']['coverage'],dict(frozen=1024,observed=896,withheld=128))
        self.assertIsNone(panels['stage8b']['formal_gate'])
        self.assertEqual(panels['03+05c-smoke']['matched_starts'],2)
        self.assertEqual(panels['03']['episodes'],560)
        self.assertEqual(panels['03']['clean'],dict(k=53,n=100,rate=0.53))
        self.assertEqual(panels['03']['task_coverage'],[16,15,12,7,3])
        self.assertEqual(panels['05d']['matched'],560)
        self.assertEqual(panels['05d']['status'],'observed')
        self.assertEqual(panels['05d']['additional_independent_trials'],0)
        clean_pairs = {'zero-to-A0D0':(1,52,0,47), 'zero-to-A0D1':(3,50,0,47),
                       'A0D0-to-A0D1':(1,0,2,97)}
        self.assertEqual(set(panels['09b']),set(clean_pairs))
        for pair,counts in clean_pairs.items():
            change = panels['09b'][pair]
            self.assertEqual(change['matched'],560)
            self.assertEqual(tuple(change['clean'][k] for k in ('both','before_only','after_only','neither')),counts)
            self.assertEqual(change['swap_gains_by_clean'],{'00':0,'01':0,'10':0,'11':0})
        self.assertEqual(panels['07b']['distinct_snapshots'],24)
        self.assertEqual(pending, [])
        self.assertEqual(len(panels), 11)
        panel = panels['07c']
        denominators = dict(validation=3120, fit=324, clean_sentinel=520)
        self.assertEqual(panel['denominators'], denominators)
        self.assertEqual(panel['complete_blocks'], 26)
        self.assertEqual(panel['independent_recount'], dict(blocks=26, denominators=denominators,
            estimates_and_intervals=238, gates=7, fit_failures=24, arithmetic_only=True))
        self.assertEqual(panel['binding_recount'], dict(blocks=26, validation_requests=3120,
            quartets_per_block=30, sources_per_block=3, arithmetic_only=True))
        self.assertEqual(panel['card_sha256'], '5508a83ebca8837c1f97119cd21b14c98326127a1a977642b3283708ad2fde06')
        self.assertEqual(panel['binding_sha256'], '10583ecab84380e8ab9393a6d42add9ae5f4f32d61d6ae66ed2e399bf315eb94')
        self.assertEqual(panel['fit_failures'], [list(key) for key in a.factor.run_keys() if key[2]])
        self.assertEqual(panel['causal_attribution'], 'not_identified')
        self.assertEqual(panel['conditional_responses'], dict.fromkeys(a.factor.CONTRASTS, 'not_identified'))
        self.assertEqual(panels['08b3']['8b']['state_changes']['changed']['k'],0)
        self.assertEqual(panels['08c']['8b']['gray']['full_quartets']['k'],4)
        for name in ('2b','8b'):
            branch = panels['08e']['panels'][name]
            self.assertEqual(branch['pairs']['grip_truth_changed']['discriminating']['k'],1)
            self.assertEqual(branch['quartets']['grip_changed']['possible'],dict(k=0,n=3,rate=0.))
            self.assertIsNone(branch['quartets']['grip_changed']['correct_if_discriminating']['rate'])
            result = panels['08d'][name]
            self.assertEqual((result['calls'],result['controls'],result['distinct_inputs']),(51,24,45))
            self.assertEqual((result['new_episodes'],result['formal_pairs'],result['conflicting_inputs']),(0,0,0))
            self.assertEqual(result['same_views'],dict(external=0,wrist=0,both=0))
            summary = result['scores']
            self.assertEqual(summary['repeat_to_history'],dict(both=0,gain=0,loss=0,neither=3))
            history = summary['by_condition']['history']
            self.assertEqual(history['route_both_correct']['n'],6)
            self.assertEqual(history['route_both_correct']['k'],int(name=='2b'))
            self.assertEqual(history['rule_changed']['k'],1 if name=='2b' else 8)
            self.assertEqual(history['grip_both_correct']['k'],0)
        check = subprocess.run(script,capture_output=True)
        self.assertEqual(check.returncode,2 if pending else 0)
        self.assertEqual(json.loads(check.stdout),doc)

    def test_factor_receipts_and_closed_loop_controls(self):
        import factor_move as move
        import factor_binding
        filename, pin = a.PROJECTIONS['07c']
        doc = a.read_pin(HERE/filename, pin)
        move.check_schedule()
        final = dict(zip(move.PENDING, (
            'bfd193c546584e0baa89dc4185840ee05f03ff70bf75e6ab60a00318258c71f8',
            'fdb31dde43aa6501462d95c56d2fe02b984f4f627a1f46c8e3fac539189eb64b',
            '5dfd5f037d2e899dbd8b987f1c2661d60795d8d644e75c8b331092e20dba949b'), strict=True))
        self.assertEqual({tuple(r['key']): r['run'] for r in doc['rows']}, move.COMPLETED | final)
        stats = a.factor.report(doc, a.factor.read(HERE/'factor_training.json'), a.factor.FIT_PIN)
        fitted = [c for r in stats['runs'][2:] for c in r['controls'].values()]
        self.assertEqual(len(fitted), 24)
        self.assertTrue(all(c['loss_delta'] < 0 and c['n'] == 12 and not c['fit_ok'] for c in fitted))
        self.assertEqual(max(c['first']['requested'] for c in fitted), 8)
        # The 30 validation starts are reused in each block, not independent across checkpoints.
        for run in factor_binding.report(doc)['runs']:
            self.assertEqual(run['all']['quartets'], 30)
            for outcome in ('four_first', 'four_strict', 'four_joint'):
                self.assertEqual(run['all']['outcomes'][outcome], dict(k=0, n=30, rate=0.))
        # Original and swapped first choices, then endpoints, collateral and clean at the final dose.
        for arm, expected in {'A0D0': (67,12,9,2,10,60,1), 'A0D1': (34,45,1,18,67,39,2),
                              'A1D0': (65,8,7,2,11,58,3), 'A1D1': (35,45,3,13,71,41,1)}.items():
            runs = [r for r in stats['runs'] if r['key'][0] == arm and r['key'][2] == 1200]
            self.assertEqual(len(runs), 3)
            rows = [[r['validation'][layout]['all'] for r in runs] for layout in ('original','swapped')]
            self.assertTrue(all(c['n'] == 60 for group in rows for c in group))
            observed = [sum(c['first']['requested'] for c in group) for group in rows]
            observed.extend(sum(c[k] for c in group) for k in ('strict','other_run3') for group in rows)
            observed.append(sum(r['clean']['strict'] for r in runs))
            self.assertEqual(tuple(observed), expected, arm)
        primary = stats['effects']['swapped_requested']['contrasts']
        self.assertEqual({k for k, v in primary.items() if v['gate']['same_nonzero_direction']},
                         {'coverage_given_A0', 'coverage_given_A1', 'coverage_average'})
        self.assertTrue(all(not v['gate']['fit_ok'] for v in primary.values()))
        for name, values in {'coverage_average': (70/360, .125, 94/360),
                             'path_average': (-4/360, -24/360, 9/360),
                             'interaction': (4/180, -7/180, 17/180)}.items():
            effect = primary[name]['1200']
            for observed, expected in zip([effect['delta'], *effect['ci95']], values, strict=True):
                self.assertAlmostEqual(observed, expected, places=12)

    def test_policy_changes_observed_counts(self):
        filename,pin = a.PROJECTIONS['09b']
        reports = a.motion.changes_report(a.read_pin(HERE/filename,pin))
        for arm in ('A0D0','A0D1'):
            probes = reports['changes']['zero-to-'+arm]['by_probe']
            self.assertEqual(len(probes),12)
            self.assertFalse(any(p['strict']['after_only'] for p in probes.values()))
            common = probes['C3b_grasp_slip']['recovery']['given_both_confirmed']['strict']
            self.assertEqual((common['before']['k'],common['after']['k'],common['n']),(2,0,5))
        self.assertEqual({p:x['strict']['after_only'] for p,x in
                          reports['changes']['A0D0-to-A0D1']['by_probe'].items() if x['strict']['after_only']},
                         {'s0':2,'C2_rebind':1,'C4c_proprio_offset':2})
        expected = {
            'zero': ((53,14,55,56,3), (105,92,91,90,71), (63,47), (20,3,0,12), (18,0,0,3)),
            'A0D0': ((1,26,0,0,0), (43,15,12,11,1), (1,0), (0,0,3,0), (0,0,0,0)),
            'A0D1': ((3,28,1,1,0), (51,22,18,17,4), (4,1), (4,0,1,0), (0,0,0,0)),
        }
        for arm,(clean,chain,paths,choices,strict) in expected.items():
            result = reports[arm]
            card = result['card']
            stage = result['stages']['by_probe']['s0']
            follow = stage['strict20_given_followed']
            self.assertEqual((stage['strict']['k'],card['probes']['s0']['k_other_run3'],
                              follow['k'],follow['n'],stage['strict20_then_terminal_loss']),clean)
            self.assertEqual(follow['rate'] is None,arm=='A0D0')
            motion = result['motion']['by_probe']['s0']
            t,e = motion['requested_targets'],motion['episodes']
            self.assertEqual((t['n'],e['n']),(110,100))
            self.assertEqual(tuple(t[k]['k'] for k in ('touched','grasp_given_touch','lift_given_grasp',
                                   'transport_given_lift','clear3_given_transport')),chain)
            self.assertEqual((e['paths_all_targets'],e['strict_given_all_paths']['k']),paths)
            groups = card['spatial_language_signatures']['quartets']
            self.assertEqual(len(groups),25)
            cells = ('orig_A','orig_B','swap_A','swap_B')
            self.assertEqual(tuple(sum(q['cells'][c]==c[-1] for q in groups) for c in cells),choices)
            self.assertEqual(tuple(sum(q['strict_outcomes'][c] for q in groups) for c in cells),strict)
