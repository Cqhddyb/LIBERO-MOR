"""Check the published measurements without running the workers or simulator."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pair_j2_333 as audit

SEAL = '032ee99f5f386a813dbb794aff7f4825ab12e2245ebd56037e3ffd33751ba30e'


class MeasuredPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc = audit.fb.read_gzip(HERE/'j2.json.gz')
        cls.card = audit.verify(doc, SEAL)
        cls.data = {r['tag']: r for r in doc['trials']}
        cls.rows = cls.card['trials']
        cls.contrasts = cls.card['comparisons']

    def test_commitment_and_clocks(self):
        self.assertEqual(audit.pin(self.card), 'f724a562b859065a2a23a6bdd238d6620dedf7e0ebc6f77194cf594572b1535b')
        self.assertEqual(self.card['replay_commitments_matched'], 8)
        for key,n in {'wall_ns':58573660900, 'camera_in_packet_ns':10271649800, 'wait_inside_wall_ns':101323400,
                      'sim_ns':112000000000, 'returned':84, 'actionable_returns':82, 'camera_pairs':224,
                      'accepted_takeovers':8, 'delegated_ticks':840, 'direct_ticks':1400}.items():
            self.assertEqual(sum(r[key] for r in self.rows.values()), n)

    def test_shoulder_motion_precedes_new_command(self):
        for k in 'ABCD':
            row = self.contrasts['Z'+k+'_H'+k]
            self.assertTrue(row['effective_j2'])
            self.assertEqual((row['first_state_difference'],row['first_over_mm'],row['ticks_over_mm']), (10,12,268))
            self.assertEqual([row['first_changed'][f] for f in ('packet','upper','skill','applied')], [20]*4)
            self.assertIsNone(row['back10_end'])
            self.assertIsNone(row['later_outside'])
            self.assertEqual(round(row['same_commands_peak_11_20_mm'],3), 6.037 if k=='A' else 6.382)

    def test_different_intention_same_writer(self):
        for k in 'CD':
            row = self.contrasts['Z'+k+'_H'+k]
            self.assertEqual((row['first_changed']['delegate'],row['queries_changed_delegation'],
                              row['writer_ticks_changed']), (50,1,0))
            for level in 'ZH':
                queries = self.data[level+k]['wire']['rows']
                self.assertFalse(queries[4]['delegate'])
                self.assertIs(queries[5]['delegate'], level == 'Z')
                self.assertEqual(queries[5]['writer'], 'direct')

    def test_same_dose_different_permissions(self):
        for level in 'ZH':
            c = self.contrasts[level+'C_'+level+'D']
            self.assertEqual((c['first_writer_difference'],c['first_command_difference'],c['first_state_difference'],
                              c['first_over_mm'],c['ticks_different_writer'],c['ticks_different_command']),
                             (70,70,70,72,60,210))
            rows = self.data[level+'D']['wire']['rows']
            self.assertEqual([q['tick'] for i,q in enumerate(rows) if i%2 and rows[i-1]['delegate'] and
                              not q['delegate'] and q['writer']=='direct' and q['upper']!=q['skill']], [70,130,170,230])

    def test_no_task_claim(self):
        self.assertIsNone(self.card['score'])
        for r in self.rows.values():
            self.assertFalse(r['strict'] or r['tolerant'] or r['goal_maintained'] or r['followed'] or r['other_run3'])
            self.assertEqual((r['touch_first'],r['grasp_first'],r['strict20']), (None,None,None))

    def test_readme_clock_cells(self):
        lines = (HERE/'j2.md').read_text(encoding='utf8').splitlines()
        for tag,r in self.rows.items():
            times = r['inside_wall_ns']
            numbers = [r['wall_ns'],times['packet'],r['camera_in_packet_ns'],times['upper_wait'],
                       times['skill_wait'],times['dispatch'],times['other']]
            fields = [tag, str(r['returned']), str(r['actionable_returns']), str(r['accepted_takeovers'])]
            fields += [f'{n/1e6:.2f}' for n in numbers]
            self.assertIn('| '+' | '.join(fields)+' |', lines)


if __name__ == '__main__':
    unittest.main()
