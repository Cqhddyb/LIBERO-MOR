from copy import deepcopy
from itertools import product
from pathlib import Path
import json
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
import vla_diag_core_overlap as v


class Overlap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eps = v.manifest()
        cls.records = [(e['episode_id'], True) for e in cls.eps]

    def run_panel(self, rows, **spec):
        return v.analyze(rows, spec, 'a'*64)

    def test_matching_marginals_can_change_joint(self):
        aligned = v.task_stats(['11100'] * 3)
        disjoint = v.task_stats(['11100','10011','01110'])
        self.assertEqual(aligned['hits'], disjoint['hits'])
        self.assertEqual((aligned['joint'],disjoint['joint']), (3,0))
        s = v.summarize(dict(a=aligned,b=disjoint))
        self.assertEqual(s['joint_at_least_1_to_5'], [1,1,1,0,0])
        self.assertEqual(s['each_condition_somewhere'], 2)
        self.assertEqual(s['no_common_slot_despite_each_passing'], ['b'])

    def test_task_bounds_not_pooled_marginals(self):
        a = v.task_stats(['11111', '10000', '11111'])
        b = v.task_stats(['00001', '11111', '11111'])
        s = v.summarize(dict(a=a,b=b))
        self.assertEqual((s['lower'], s['upper']), (2,2))
        self.assertEqual(min(s['marginal_strict']), 6)

    def test_sharp_bounds_all_triples(self):
        possible = {}
        for a,b,c in product(range(32), repeat=3):
            counts = tuple(x.bit_count() for x in (a,b,c))
            possible.setdefault(counts, set()).add((a&b&c).bit_count())
        for counts,values in possible.items():
            self.assertEqual(v.bounds(counts), (min(values),max(values)))

    def test_all_pass_all_slots(self):
        card = self.run_panel(self.records[::-1])
        self.assertEqual(card['clean'], 100)
        for item in card['panels'].values():
            if item['status'] == 'no_support':
                self.assertIsNone(item['summary'])
                continue
            s = item['summary']
            self.assertEqual(s['joint_at_least_1_to_5'], [s['tasks']]*5)
            self.assertEqual(s['joint_strict'],s['slots'])

    def test_zero_opportunity(self):
        card = self.run_panel([(key,False) for key,_ in self.records])
        s = card['panels']['physical']['summary']
        self.assertEqual(s['joint_strict'],0)
        self.assertIsNone(s['joint_given_clean'])
        self.assertEqual(s['no_common_slot_despite_each_passing'],[])
        self.assertEqual(v.panel({}, ('s0','x'), set(), {})['status'], 'no_support')

    def test_no_reduced_sensor_or_language_panel(self):
        spec = dict(uses_language=False,uses_proprio=False,rgb_views=['agentview_image'])
        skip = {'C2_rebind','C1C2_swapped_B','C4b_wrist_blackout','C4c_proprio_offset'}
        allowed = [(e['episode_id'],True) for e in self.eps if e['probe'] not in skip]
        card = self.run_panel(allowed, **spec)
        self.assertEqual(card['nc'],sorted(skip))
        for k in ('all_sensors','changed_request'):
            self.assertEqual(card['panels'][k]['status'],'NC')
            self.assertIsNone(card['panels'][k]['summary'])
        self.assertEqual(card['panels']['mask_control']['status'],'evaluated')
        with self.assertRaises(ValueError):
            self.run_panel(allowed+[(e['episode_id'],False) for e in self.eps if e['probe'] in skip], **spec)
        with self.assertRaises(ValueError):
            self.run_panel(allowed)

    def test_partial_duplicate_unknown_non_boolean(self):
        key = self.records[0][0]
        for first in ([],[self.records[1]],[('extra',True)],[(key,1)],[(key,None)]):
            with self.subTest(first=first), self.assertRaises(ValueError):
                self.run_panel(first+self.records[1:])
        with self.assertRaises(ValueError):
            v.analyze(self.records, {}, 'unbound')

    def test_schedule_mismatch(self):
        for k, value in [('seed',-1),('pair_group_id','different'),('init_index',True),('probe','bad')]:
            edited = deepcopy(self.eps)
            edited[0][k] = value
            with self.subTest(field=k), self.assertRaises(ValueError):
                v.index(edited)

    def test_documented_native_table_and_witnesses(self):
        doc = json.loads((HERE/'cards.json').read_bytes())['native']
        lines = (HERE/'README.md').read_text(encoding='utf8').splitlines()
        start = next(i for i,s in enumerate(lines) if s.startswith('| Native policy |')) + 2
        order = ('openvla_oft','pi05','univla','groot_n1','cogact','pi0_fast','smolvla',
                 'intact_zero','tbdvla','molmoact2_libero')
        for i,key in enumerate(order):
            expected = []
            for p in v.PANELS:
                s = doc[key]['panels'][p]['summary']
                expected.append('NC' if s is None else
                                f"{s['joint_strict']} ({s['each_condition_somewhere']}→{s['joint_at_least_1_to_5'][0]})")
            self.assertEqual([c.strip() for c in lines[start+i].split('|')[2:-1]],expected)
        start = next(i for i,s in enumerate(lines) if s.startswith('| Milk |'))
        panel = doc['tbdvla']['panels']['mask_control']
        for i,task in enumerate(('object_06_milk','goal_01_open_top_drawer_put_bowl','l10_02_mug_microwave_close')):
            for j,w in enumerate(panel['by_task'][task]['columns']):
                self.assertEqual(''.join(x.strip() for x in lines[start+i*3+j].split('|')[3:-1]),w)
            self.assertEqual(panel['by_task'][task]['joint'],0)

    def test_smoke_is_not_core(self):
        smoke = HERE.parent/'codex-029-user-benchmark'/'smoke'
        proc = subprocess.run([sys.executable, '-B', '-I', v.__file__, '--out', smoke, '--text'],
                              capture_output=True, timeout=80)
        self.assertNotEqual(proc.returncode,0)
        self.assertIn(b'requires a complete Core self-check',proc.stderr)
        self.assertFalse(proc.stdout)


if __name__ == '__main__':
    unittest.main()
