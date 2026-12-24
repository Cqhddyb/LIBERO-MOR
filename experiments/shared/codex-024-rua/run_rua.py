"""Run a held-out-from-Pace smoke pair or a preregistered 39-pair RUA shard."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np

from tool_pace import HERE, LocalAgent, ToolPace
from expansion_contract import check_manifest, PINS
from pace_engine import PACE_REPRESENTATIVE_TASKS

CORE = HERE.parent / 'vla-diag-four-suite-core-probes'
sys.path.insert(0, str(CORE))
TRACKS = ('lockstep', 'pace_budgeted_realtime')
SMOKE_ID = 'spatial_00_between_plate_ramekin__init4__s0'


def select(manifest, smoke):
    check_manifest(manifest)
    formal = [e for e in manifest['episodes'] if e['task_uid'] in PACE_REPRESENTATIVE_TASKS
              and e['probe'] in ('s0', 'C3a_displacement') and e['init_index'] in (0, 1, 2)]
    dev, = [e for e in manifest['episodes'] if e['episode_id'] == SMOKE_ID]
    if len(formal) != 39 or dev in formal:
        raise ValueError('Pace selection mismatch')
    return [dev] if smoke else formal


def verify_bridge():
    proof = json.loads((HERE / 'bridge_check.json').read_bytes())
    baseline = json.loads((HERE.parent / 'codex-022/summary.json').read_bytes())
    if not (proof['formal_n'] == 0 and proof['bridge'] == baseline and baseline['accepted'] and
            len(set(proof['cpu_verified_cells'])) == 4 and proof['cpu_control_sha256'] ==
            '5158a873b92bd7e54478215d12e5141b0e113d7214f20ff9477d49207a09c0bc'):
        raise RuntimeError('Private quartet bridge proof missing or changed')


def run(args):
    verify_bridge()
    os.environ.update(CUDA_VISIBLE_DEVICES=str(args.gpu), MUJOCO_EGL_DEVICE_ID=str(args.gpu),
                      MUJOCO_GL='egl', PYOPENGL_PLATFORM='egl', CUDA_DEVICE_ORDER='PCI_BUS_ID')
    from core_spec import CORE_TASKS, assert_seal_compliance
    from auditable_verifier import make_deterministic_env, run_audited_episode
    from run_feasibility_audit import load_task_assets, run_pure_cpu_subprocess_replay
    assert_seal_compliance()
    episodes = select(json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes()), args.smoke)
    if not 0 <= args.shard < args.shards <= len(episodes):
        raise ValueError('Invalid shard')
    if not args.smoke:
        if not args.smoke_proof:
            raise ValueError('Formal evaluation requires an accepted dev pair')
        proof = json.loads(args.smoke_proof.read_bytes())
        if not (proof['accepted'] and proof['formal_n'] == 0 and proof['episode_id'] == SMOKE_ID):
            raise ValueError('Missing accepted smoke proof')
    tasks = {t.task_uid: t for t in CORE_TASKS}
    out = args.out / ('dev' if args.smoke else 'formal')
    out.mkdir(parents=True, exist_ok=True)
    worker = LocalAgent(args.python, args.checkpoint)
    try:
        print(json.dumps(worker.info), flush=True)
        if worker.info['revision'] != PINS['qwen']['revision'] or worker.info['simulator_imported']:
            raise RuntimeError('Agent identity / isolation')
        if not args.smoke and worker.info != proof['agent']:
            raise RuntimeError('Agent or device differs from smoke')
        for ep in episodes[args.shard::args.shards]:
            uid = ep['episode_id']
            dest = out / uid
            if (dest / 'pair.json').is_file():
                prior = json.loads((dest / 'pair.json').read_bytes())
                if prior['episode_id'] != uid or not prior['accepted'] or prior['agent'] != worker.info:
                    raise ValueError('Cannot resume rejected or mismatched pair')
                continue
            dest.mkdir(exist_ok=True)
            spec = tasks[ep['task_uid']]
            path, states = load_task_assets(spec)
            state = states[ep['init_index']]
            rows = []
            with tempfile.TemporaryDirectory(dir=dest) as scratch:
                for track in TRACKS:
                    ctrl = ToolPace(worker.query, track)
                    env = make_deterministic_env(path, use_camera=True, gpu_id=args.gpu)
                    try:
                        res = run_audited_episode(env, ep, state, ctrl, c3_shift_xy=ep.get('audited_c3_shift_xy'),
                                                  record_actions=True)
                    finally:
                        env.close()
                    actions = res['_executed_actions']
                    np.save(dest / f'{track}.npy', actions, allow_pickle=False)
                    (dest / f'{track}.calls.json').write_text(json.dumps(ctrl.calls, allow_nan=False))
                    cpu = run_pure_cpu_subprocess_replay(path, ep, state, actions, res, Path(scratch))
                    if not (cpu['passed'] and cpu['terminal_state_exact'] and cpu['handover_match'] and cpu['score_match']):
                        raise RuntimeError(f'{uid} {track}: replay failure {cpu}')
                    timing = ctrl.episode_telemetry(c3a_trigger_step=res['probe_events'].get('c3a_trigger_step'))
                    counts = {k: sum(c[k] for c in ctrl.calls) for k in ('tool_ticks', 'hold_ticks', 'delay_ticks')}
                    if (sum(counts.values()) != ep['max_steps'] or len(actions) != ep['max_steps'] or
                            counts['delay_ticks'] != timing['starvation_steps']):
                        raise RuntimeError('Physical accounting mismatch')
                    counts['motion_ticks'] = int(np.count_nonzero(np.abs(actions[:, :6]).max(axis=1) > 1e-6))
                    counts['unique_responses'] = len({c['text'] for c in ctrl.calls})
                    counts['adjacent_repeats'] = sum(a['text'] == b['text'] for a, b in zip(ctrl.calls, ctrl.calls[1:]))
                    counts['accepted_moves'] = sum(c['status'] == 'accepted' for c in ctrl.calls)
                    counts['stop'] = sum(c['status'] == 'stop' for c in ctrl.calls)
                    counts['rejected'] = len(ctrl.calls) - counts['stop'] - counts['accepted_moves']
                    row = dict(episode_id=uid, track=track, counts=counts, score=res['score'], cpu=cpu,
                               handover=res['handover_state_sha256'], terminal=res['terminal_state_sha256'],
                               actions_sha256=hashlib.sha256(actions.tobytes()).hexdigest(),
                               calls_sha256=hashlib.sha256((dest / f'{track}.calls.json').read_bytes()).hexdigest(),
                               probe_events=res['probe_events'], pace_telemetry=timing)
                    rows.append(row)
                    print(uid, track, counts, 'cpu_exact', cpu['terminal_state_exact'], flush=True)
            if rows[0]['handover'] != rows[1]['handover']:
                raise RuntimeError('Unpaired handover')
            ok = not args.smoke or all(r['counts']['motion_ticks'] > 0 for r in rows)
            doc = dict(episode_id=uid, accepted=ok, formal_n=0 if args.smoke else 1, agent=worker.info, rows=rows)
            tmp = dest / 'pair.tmp'
            tmp.write_text(json.dumps(doc, indent=2, allow_nan=False) + '\n')
            tmp.replace(dest / 'pair.json')
            if not ok:
                raise RuntimeError('No executed MOVE on a smoke track')
    finally:
        worker.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--python', required=True)
    p.add_argument('--checkpoint', type=Path, required=True)
    p.add_argument('--gpu', type=int, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--shard', type=int, default=0)
    p.add_argument('--shards', type=int, default=1)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--smoke', action='store_true')
    mode.add_argument('--smoke-proof', type=Path)
    run(p.parse_args())
