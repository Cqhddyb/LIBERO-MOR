"""Offline contract and reporting invariants. No simulator, accelerator, or credentials needed."""

import json
import sys
import tempfile
import unittest
from argparse import Namespace
from copy import deepcopy
from pathlib import Path

import evidence
import numpy as np
import vla_diag as v
from vla_diag_example import INTERFACE


class External(unittest.TestCase):
    def test_manifest_and_nc(self):
        all_eps, nc = v.selection('core', v.contract(INTERFACE))
        self.assertEqual((len(all_eps), nc), (560, {}))
        self.assertFalse(any(e['suite'] == 'libero_object' and e['suite_task_index'] >= 7 for e in all_eps))
        spec = v.contract(dict(INTERFACE, wrist=False, uses_proprio=False, uses_language=False))
        subset, nc = v.selection('core', spec)
        self.assertEqual((len(subset), sum(nc.values())), (375, 185))
        self.assertEqual(len(v.selection('smoke', spec)[0]), 1)
        with self.assertRaises(ValueError):
            v.contract(dict(INTERFACE, horizon=True))
        with self.assertRaises(ValueError):
            v.selection('other', spec)

    def test_privileged_fields_never_serialized(self):
        x = {
            v.EXT: np.zeros((256, 256, 3), np.uint8),
            'instruction': 'forbidden',
            'goal': 'forbidden',
            'task_name': 'forbidden',
            'reward': 1,
            'done': True,
            'sim': 'forbidden',
        }
        packet = v.encode(
            x, v.contract(dict(INTERFACE, wrist=False, uses_proprio=False, uses_language=False))
        )
        head, pixels = packet.split(b'\n', 1)
        self.assertEqual(json.loads(head), dict(op='predict', state={}, views=[v.EXT]))
        self.assertEqual(pixels, bytes(256 * 256 * 3))

    def test_worker(self):
        args = Namespace(adapter=v.HERE / 'vla_diag_example.py', gpu=None, worker_python=sys.executable)
        with v.worker(args) as c:
            c.smoke_check()
            c.queue.append('stale')
            c.reset(task_name='forbidden')
            self.assertFalse(c.queue)

    def test_out_of_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / 'bad.py'
            adapter.write_text((v.HERE / 'vla_diag_example.py').read_text().replace('= -1.0', '= 2.0'))
            args = Namespace(adapter=adapter, gpu=None, worker_python=sys.executable)
            with self.assertRaises(ValueError):
                with v.worker(args) as c:
                    c.smoke_check()

    def fixture(self, root, mode='smoke'):
        eps, nc = v.selection(mode, v.contract(INTERFACE))
        rows, replays = [], []
        for i, e in enumerate(eps):
            fields = {
                k: deepcopy(e[k])
                for k in (
                    'episode_id',
                    'suite',
                    'task_uid',
                    'task_name',
                    'init_index',
                    'instruction',
                    'probe',
                    'dimension',
                    'primary_targets',
                    'seed',
                    'pair_group_id',
                )
            }
            score = dict(
                horizon=e['max_steps'],
                strict=False,
                relaxed=False,
                grasp_first=17 if i == 0 else None,
                goal_first=35 if i else None,
                followed=False,
                strict20=None,
                other_run3=False,
            )
            rows.append(
                dict(
                    **fields,
                    cpu_replay_passed=True,
                    cpu_terminal_state_exact=True,
                    score=score,
                    handover_state_sha256='0' * 64,
                    probe_events={},
                )
            )
            replays.append(
                dict(
                    episode_id=e['episode_id'],
                    passed=True,
                    terminal_state_exact=True,
                    score_match=True,
                    handover_match=True,
                )
            )

        def save():
            ledger = root / 'episodes.jsonl'
            replay = root / 'replay.json'
            ledger.write_bytes(b''.join(json.dumps(r).encode() + b'\n' for r in rows))
            rep = dict(
                n_replayed=len(eps),
                n_passed=len(eps),
                n_terminal_state_exact=len(eps),
                model_id=v.Client.model_id,
                replays=replays,
            )
            replay.write_bytes(json.dumps(rep).encode())
            meta = dict(
                schema=v.SCHEMA,
                split=mode,
                adapter=dict(interface=INTERFACE),
                nc=nc,
                official=False,
                manifest_sha256=v.MANIFEST_HASH,
                ledger_sha256=v.digest(ledger),
                replay_sha256=v.digest(replay),
            )
            (root / 'run.json').write_bytes(json.dumps(meta).encode())

        save()
        return rows, replays, save

    def test_complete_synthetic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root, 'core')
            c = v.rebuild(root)
            denom = c['dimensions']['Clean']['n_episodes']
            self.assertEqual(denom, 100)
            self.assertEqual(c['diagnostics']['binding']['all']['swapped_trials'], 50)
            goal = c['failure_stage_attribution']['clean_s0_funnel']['transport_goal_reached']
            self.assertEqual(
                (goal['k'], goal['n_cond_grasp'], goal['k_goal_and_grasp'], goal['rate_cond_grasp']),
                (99, 1, 0, 0.0),
            )
            self.assertEqual(c['pace']['status'], 'untested')
            self.assertEqual(c['diagnostics']['tasks_at_least_1_to_5'], [0] * 5)

    def test_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows, replays, save = self.fixture(root)
            self.assertEqual(v.rebuild(root)['diagnostics']['binding']['status'], 'untested')
            for rec, k, val in (
                (rows[1], 'episode_id', rows[0]['episode_id']),
                (rows[1], 'seed', -1),
                (replays[1], 'terminal_state_exact', False),
                (rows[1], 'handover_state_sha256', 'a' * 64),
            ):
                old = rec[k]
                rec[k] = val
                save()
                with self.assertRaises(ValueError):
                    v.rebuild(root)
                rec[k] = old
            rows.pop()
            save()
            with self.assertRaises(ValueError):
                v.rebuild(root)


class Limits(unittest.TestCase):
    def test_nonidentifiability(self):
        d = evidence.calibration()
        for arch in d.values():
            self.assertIn('ABBA', arch['original_only']['minimizing_weights_by_signature'])
        self.assertEqual(d['additive']['balanced']['correct_range_out_of_four'], [3, 3])
        self.assertEqual(d['interaction']['balanced']['correct_range_out_of_four'], [4, 4])

    def test_ledger(self):
        d = evidence.build()
        self.assertEqual(d, evidence.audit.read(evidence.HERE / 'evidence.json'))
        group = d['matched']['both_models_original_both_strict']
        self.assertEqual(sum(group['paired_swaps_pi0_fast_then_cogact'].values()), 2 * group['groups'])
        self.assertEqual(d['models']['intact_zero'], {'status': 'NC'})
