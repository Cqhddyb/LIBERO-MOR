from copy import deepcopy
import unittest

import sensor_card as s


class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=s.read(s.HERE/'development.json.gz')

    def test_admission_and_count(self):
        d=s.recount(True)
        p=d['panels']['development']
        self.assertEqual((d['reused_controls'],d['new_cpu_replays'],d['new_lockstep_cost']['requests']),(4,12,288))
        for name,arm in p['by_channel'].items():
            self.assertEqual(arm['eligible']+arm['invalid'],4)
            self.assertEqual(p['common'][name]['matched']['strict']['pairs'],len(p['common_indices']))

    def test_missing_effect_excluded_from_intersection_only(self):
        rows=deepcopy(self.rows)
        for r in rows:
            r['effect']['status']='eligible'
            r['effect']['reasons']=[]
        rows[0]['effect'].update(status='invalid',reasons=['prior_states_differ'])
        p=s.compare(rows)
        self.assertEqual(p['common_indices'],[1,2,3])
        self.assertEqual(p['by_channel']['external']['eligible'],3)
        self.assertEqual(p['by_channel']['wrist']['eligible'],4)
        self.assertEqual(p['common']['wrist']['eligible'],3)
        self.assertEqual(p['by_channel']['external']['all_dispatch_cost']['requests'],96)
        for r in rows[::3]:
            r['effect']['status']='invalid'
        empty=s.compare(rows)['common']['eef_y']
        self.assertIsNone(empty['first_chunk_changed']['rate'])
        self.assertIsNone(empty['matched']['strict']['clean']['rate'])

    def test_integrity(self):
        for issue in ('missing','reorder','replay','exposure','timing','effect'):
            rows=deepcopy(self.rows)
            r=rows[0]
            if issue=='missing': rows.pop()
            if issue=='reorder': rows.reverse()
            if issue=='replay': r['replay']['actions']='a'*64
            if issue=='exposure': r['sensor']['delivered']['robot0_eef_quat']='0'*64
            if issue=='timing': r['online']['changed_queries']=[37]
            if issue=='effect': r['effect']['max_abs_first_chunk']=23
            with self.subTest(issue=issue),self.assertRaises(ValueError):
                s.validate('development',rows)

    def test_complete_shared_panel_and_receiver_contact(self):
        d=s.recount()
        p=d['panels']['combined']
        self.assertEqual(p['common_indices'],list(range(20)))
        self.assertEqual((d['new_cpu_replays'],d['new_lockstep_cost']['requests']),(60,1440))
        lost=[r for r in d['dispatch'] if r['clean']['strict'] and not r['perturbed']['strict']]
        self.assertEqual([(r['init'],r['goal']) for r in lost],[(0,'ar')]*3)
        rows=s.read(s.HERE/'other_starts.json.gz')
        for r,ticks in zip(lost,(1,10,9),strict=True):
            proc=rows[r['slot']-12]['physical']['process']
            self.assertEqual(proc['terminal']['terminal_contact_steps'],{'basket_1':ticks})
            self.assertTrue(proc['quality']['tolerant'])
