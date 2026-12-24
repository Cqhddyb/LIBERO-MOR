from pathlib import Path
import json
import tempfile
import unittest

import audit_expansion as a


class AuditTests(unittest.TestCase):
    def test_reproduce_archived_counts_and_rank(self):
        data = a.verify(a.HERE / 'historical', historical=True)
        self.assertEqual((data['core_n'], data['pace_n']), (4135, 1248))
        p = data['pace_paired']['pi0_fast']
        self.assertEqual((p['lost'], p['gained'], p['lockstep'], p['realtime']), (20, 1, 29, 10))
        with self.assertRaises(ValueError):
            a.verify(a.HERE / 'historical')

    def test_nc_wrong_label_and_missing_rows_are_not_silent(self):
        mid = 'intact_zero'
        card = a.frozen_card(mid)
        rec = a.read(a.HERE / 'historical/ledger.json')['models'][mid]
        core, pace = a.specs()
        for broken in (dict(rec, core=rec['core'].replace('-', '0', 1)), dict(rec, core=rec['core'][:-1]),
                       dict(rec, tracks=dict(rec['tracks'], lockstep='0'*39))):
            with self.assertRaises(ValueError):
                a.decode(mid, card, broken, core, pace)

    def test_aligned_gate_and_pinned_identity(self):
        for mid in a.SHARDS:
            g = a.read(a.HERE / 'aligned' / f'gate03_{mid}.json')
            a.validate_gate(mid, g)
            for bad in (dict(g, revision='bad'), dict(g, gpu_name='CUDA_GPU'), dict(g, replan_horizon=16),
                        dict(g, device_route=dict(g['device_route'], egl_index=g['device_route']['cuda_physical_index']))):
                with self.assertRaises(ValueError):
                    a.validate_gate(mid, bad)

    def test_tick_boundary_uses_raw_precision_and_truncated_final_wait(self):
        # 1 hold + 10 actions, then only 2 of the 49 proposed holds fit.
        clock = dict(mode='pace_budgeted_realtime', synthetic_delay_steps=0, n_steps=13, n_replans=2,
                     simulated_physical_ms=650, starvation_steps=3, queue_starvation_rate=round(3/13, 6),
                     mean_observation_age_ms=226.923, p95_observation_age_ms=470.,
                     rtf_episode=round(2650.0001/650, 6),
                     replan_latencies_ms=[50., 2600.], total_infer_wall_ms=2650.)
        row = dict(pace_telemetry=clock, replan_ms_raw=[50.0001, 2600.])
        a.validate_clock(row, 13, 'pace_budgeted_realtime', 10)
        row['replan_ms_raw'][0] = 49.9999
        with self.assertRaises(ValueError):
            a.validate_clock(row, 13, 'pace_budgeted_realtime', 10)

    def test_overlap_and_damaged_replay_fail_even_in_progress_mode(self):
        core, _ = a.specs()
        e = core[0]
        cpu = dict(episode_id=e['episode_id'], passed=True, terminal_state_exact=True, score_match=True, handover_match=True)
        binding = dict(gate_sha256='hash', gpu_name=a.GPU, shard_id=0, num_shards=6, mode='core560',
                       device_route=dict(method='EGL_CUDA_DEVICE_NV', cuda_physical_index=1, egl_index=2))
        row = dict(e, cpu_replay_passed=True, cpu_terminal_state_exact=True, model_id='tbdvla',
                   replan_latencies_ms=[200]*19, score=dict(horizon=220, strict=False), cpu_replay=cpu,
                   run_binding=binding, executed_actions_sha256='1'*64, terminal_state_sha256='2'*64,
                   handover_state_sha256='3'*64)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / 'episodes_tbdvla_shard0of6.jsonl'
            line = json.dumps(row) + '\n'
            def load(partial=True):
                return a.read_shards(root, 'tbdvla', core, False, 'hash', partial=partial)
            f.write_text(line)
            self.assertEqual(len(load()), 1)
            with self.assertRaises(ValueError):
                load(False)
            for text in (line*2, json.dumps(dict(row, cpu_replay=dict(cpu, terminal_state_exact=False)))+'\n',
                         json.dumps(dict(row, run_binding=dict(binding, shard_id=3)))+'\n'):
                f.write_text(text)
                with self.assertRaises(ValueError):
                    load()
            with self.assertRaises(ValueError):
                a.check_handover([row], [dict(row, handover_state_sha256='4'*64)])

    def test_ten_policy_export_and_preserved_archive(self):
        out = a.HERE / 'ten_policy'
        data = a.verify(out)
        self.assertEqual((data['core_n'], data['pace_n']), (5255, 1560))
        for ext in ('csv', 'md'):
            name = f'table1_multidim_capabilities.{ext}'
            old = (a.OLD / name).read_text(encoding='utf8').splitlines()
            new = (out / name).read_text(encoding='utf8').splitlines()
            self.assertEqual([line for line in new if line in old], old)
        for mid, rec in a.read(out / 'matched_context.json').items():
            self.assertEqual(sum(x['n'] for x in rec['lockstep_to_pace'].values()), 39)
            self.assertEqual(rec['matched_clean_to_wrist_blackout']['n'], 40)
            self.assertEqual(sum(x['lost'] for x in rec['lockstep_to_pace'].values()), data['pace_paired'][mid]['lost'])

    def test_lockstep_and_core_must_agree_beyond_success(self):
        row = dict(episode_id='e', handover_state_sha256='a', terminal_state_sha256='b',
                   executed_actions_sha256='c', score={'strict': True})
        a.check_handover([row], [dict(row, track='lockstep')])
        with self.assertRaises(ValueError):
            a.check_handover([row], [dict(row, track='lockstep', executed_actions_sha256='d')])
        a.check_handover([row], [dict(row, track='pace_budgeted_realtime', executed_actions_sha256='d')])
