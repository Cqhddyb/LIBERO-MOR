import json
import unittest

import diagnose_fixed as d


RULE = dict(hold_steps=10, max_peak_m=.02, max_peak_deg=15, no_terminal_target_contact=True)


def sample(goals='1'*40, contacts=None, motion=(.02,15)):
    receipt = dict(goals=goals, contacts=contacts or {}, targets=['cube'], receivers=['plate'],
                   predicates=[['on', 'cube', 'plate']], peak_motion={'cup':motion,'plate':[1,179],'cube':[2,95]},
                   target_xyz={'cube':[[0.,0.,0.]]*(len(goals)+1)})
    return d.physical_metrics(receipt, RULE)


class Diagnose(unittest.TestCase):
    def test_weak_and_strict_are_not_nested(self):
        brush = sample(contacts={'40':{'cup':1}})
        self.assertFalse(brush['strict'])
        self.assertFalse(brush['relaxed'])
        self.assertTrue(brush['weak_success'])
        self.assertEqual(brush['weak_success_reasons'], ['benign_collateral'])
        for motion in [(.02001,0), (0,15.01)]:
            moved = sample(motion=motion)
            self.assertTrue(moved['strict'])
            self.assertFalse(moved['weak_success'])
        self.assertFalse(sample(contacts={'31':{'cube':2}})['weak_success'])
        self.assertTrue(sample(contacts={'31':{'plate':1}})['relaxed'])

    def test_hit_loss_recovery_and_censoring(self):
        lost = sample('1'*30+'0'*10)
        self.assertTrue(lost['strict20'])
        self.assertFalse(lost['strict'])
        self.assertFalse(lost['weak_success'])
        self.assertIsNone(lost['events']['recovery'])
        rec = sample('1'*10+'0'+'1'*29)
        self.assertEqual(rec['events']['recovery'], 12)
        self.assertTrue(rec['strict'])
        self.assertFalse(rec['strict20'])
        self.assertIsNone(sample('0'*30+'1'*10)['strict20'])

    def test_contact_cycle_requires_same_target_and_separation(self):
        masks = [{'cube':3}]*4 + [{'cube':1}] + [{'cube':3}]*3 + [{}] + [{'cube':3}]*3
        track = [[0,0,0]]*4 + [[.025,0,0]]*9
        self.assertEqual(d.contact_cycle('cube', masks, track),
                         dict(first_grasp=3, transport=4, release=9, regrasp=12))
        self.assertIsNone(d.contact_cycle('plate', masks, track)['first_grasp'])

    def test_wait_all_ticks_latency_refills_only(self):
        frames = [dict(wait_ns=v, wall_ns=i*50000000, sim_s=i*.05, query=i in (1,6))
                  for i,v in enumerate([10000000,500,500,500,500,20000000],1)]
        measured, full = d.timing(frames)
        self.assertEqual(measured['p50_latency_ms'], 15)
        self.assertAlmostEqual(full['policy_wait_s'], .030002)
        self.assertAlmostEqual(full['rtf'], 1)
        self.assertIsNone(d.time_until(frames, None))
        self.assertAlmostEqual(d.time_until(frames, 1)['policy_wait_s'], .01)

    def test_actual_trial_card_rebuild(self):
        data = d.make()
        self.assertEqual(data, json.loads((d.HERE/'diagnostics.json').read_bytes()))
        self.assertEqual(d.markdown(data), (d.HERE/'metrics.md').read_text(encoding='utf8'))
        self.assertEqual(data['status_counts'], dict(scored=74, invalid=10, NC=12))
        for record in data['episodes']:
            if record['status'] != 'scored':
                self.assertTrue(all(record[k] is None for k in d.card.OUTCOMES))
        self.assertEqual(data['conditions']['ambiguous_instruction']['paired']['strict']['n'], 8)
        self.assertEqual(data['conditions']['clean']['strict_lost_by_end'], 2)
        self.assertEqual(data['cards']['clean']['process_events']['first_grasp']['denominator'], 9)
        self.assertIsNone(data['cards']['clean']['process_events']['drop']['rate'])
        self.assertIsNone(data['cards']['proprio_dropout_zero']['outcomes']['strict']['rate'])
