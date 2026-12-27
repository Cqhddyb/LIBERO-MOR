from copy import deepcopy
import json
import unittest

import tracks113 as tracks
from vla_diag_rua_tracks import compare, digest, validate


class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = json.loads((tracks.HERE/'profiles.json').read_bytes())

    def test_actual_ledger(self):
        result = tracks.check()
        self.assertEqual(result['scopes'], dict(descriptive_episode=1, feedback_only_suffix=3,
                                                runtime_control_only=6, separate=56))
        self.assertEqual(result['policy_latency_pairs'], 0)
        self.assertEqual(len(result['comparisons']), 66)
        self.assertFalse(any(v['ranking_authorized'] for v in result['comparisons'].values()))

    def test_hardware_and_memoization(self):
        a, b = self.profiles['031'], self.profiles['100']
        result = compare(a, b)
        self.assertEqual(result['common'], 40)
        self.assertEqual(result['scope'], 'descriptive_episode')
        self.assertTrue({'runtime', 'cache'} <= set(result['timing_exclusions']))
        self.assertFalse(result['compare_policy_latency'])
        self.assertEqual(compare(dict(a, clock='continuous'), dict(b, clock='continuous'))['scope'], 'separate')

    def test_scoped_latency(self):
        # Synthetic all-fresh profiles can be compared when a common timing proof exists.
        a = dict(self.profiles['100'], timing_match=digest('controlled'))
        b = deepcopy(a)
        b['policy'] = digest('another')
        for cell in b['cells']:
            cell['key'] = digest([cell['key'], 2])
        self.assertTrue(compare(a,b)['compare_policy_latency'])
        for key, x in [('timing_match', None), ('time_boundary','full_including_declaration'),
                       ('sensor_cache','frame'), ('runtime',digest('different'))]:
            self.assertFalse(compare(a, dict(b, **{key:x}))['compare_policy_latency'])

    def test_sensors_authority_and_budget(self):
        a, b = self.profiles['031'], self.profiles['100']
        for key, x in [('caller',sorted(b['caller']+['depth'])), ('tools',['proprio']), ('privileged',True),
                       ('tool_pin',digest('changed')), ('control','delegated_osc'), ('hz',10), ('ticks',300),
                       ('judge',digest('self-report')), ('max_new_tokens',25), ('decision_ticks',[0,139,240,280])]:
            with self.subTest(key=key):
                r = compare(a, dict(b, **{key:x}))
                self.assertEqual(r['scope'], 'separate')
                self.assertIn(key, r['physical_differences'])
        self.assertEqual(compare(dict(a, privileged=True),dict(b, privileged=True))['scope'], 'separate')

    def test_basis_and_feedback(self):
        a, b = self.profiles['111_same_masked'], self.profiles['111_same_shown']
        self.assertEqual(compare(a,b)['scope'], 'feedback_only_suffix')
        self.assertEqual(compare(a, self.profiles['111_other_shown'])['scope'], 'separate')
        self.assertEqual(compare(a, dict(b, policy=digest('changed')))['scope'], 'separate')
        c = deepcopy(b)
        c['cells'][-1]['basis'] = digest('mismatched')
        self.assertEqual(compare(a,c)['scope'], 'separate')
        self.assertEqual(compare(a, self.profiles['100'])['scope'], 'separate')
        self.assertEqual(compare(a,a)['scope'], 'separate')

    def test_no_denominator_or_unknown_coercion(self):
        a = self.profiles['100']
        for alt in [dict(a,cells=a['cells'][1:]), dict(a,cells=a['cells']+a['cells'][:1]),
                    dict(a, caller=['unknown']), dict(a, tools=[]), dict(a, timing_match='unk'),
                    dict(a, practice=digest('hidden')), dict(a, privileged=None), dict(a, hz=True),
                    dict(a, policy=None), dict(a, ticks=100), dict(a, extra='ok')]:
            with self.assertRaises(ValueError):
                validate(alt)
        for key, x in [('fresh',3), ('reused',1), ('basis',digest('history')), ('key',a['cells'][0]['key'])]:
            alt = deepcopy(a)
            alt['cells'][1][key] = x
            with self.assertRaises(ValueError):
                validate(alt)

    def test_replay_has_no_policy_score(self):
        a, b = self.profiles['112_hybrid_cache'], self.profiles['112_direct_repeat']
        self.assertEqual(compare(a,b)['scope'], 'runtime_control_only')
        self.assertFalse(compare(a,b)['compare_policy_latency'])
        self.assertEqual(compare(a, self.profiles['100'])['scope'], 'separate')
        with self.assertRaises(ValueError):
            validate(dict(a, policy=self.profiles['100']['policy']))
