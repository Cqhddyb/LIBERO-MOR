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
