"""One fixed development group only. Linux, one idle CUDA/EGL device, lockstep only."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

import numpy as np

from supervisor import (ARMS, CORE, HERE, PROMPT_SHA, SEED, SOURCE, TICKS, Supervisor,
                        require, select_dev)
import pi_worker
from expansion_contract import PINS, resolve_egl_device
from tool_pace import LocalAgent
from audit_dev import summarize


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, allow_nan=False, sort_keys=True) + '\n').encode())
    return sha(path.read_bytes())


def smi(*args):
    return subprocess.check_output(['nvidia-smi', *args], text=True, timeout=20).strip()


def idle(gpu):
    args = ['-i', str(gpu), '--format=csv,noheader,nounits']
    mem, util = map(int, smi(*args, '--query-gpu=memory.used,utilization.gpu').split(','))
    require(not smi(*args, '--query-compute-apps=pid') and mem < 100 and util == 0, 'GPU is busy')


def attest(gpu, expert, vlm):
    roles = {os.getpid(): 'G', expert.proc.pid: 'C', vlm.proc.pid: 'C'}
    lines = [s.split() for s in smi('pmon', '-c', '1', '-s', 'm').splitlines() if not s.startswith('#')]
    seen = [(int(g), int(pid), kind) for g, pid, kind, *_ in lines if pid.isdigit()
            and (int(g) == gpu or int(pid) in roles)]
    require(sorted(seen) == sorted((gpu, pid, role) for pid, role in roles.items()), 'GPU routing/occupancy mismatch')
    return dict(renderer='G', expert='C', supervisor='C', same_gpu=True)


class Client:
    # Both stock implementations use one private length-fixed socket. The child has its own CUDA mask.
    reset, step = pi_worker.Pi.reset, pi_worker.Pi.step
    read, query = LocalAgent.read, LocalAgent.query


@contextmanager
def child(gpu, python, *, checkpoint=None):
    env = {k: os.environ[k] for k in ('HOME', 'PATH', 'LD_LIBRARY_PATH', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS',
                                     'OPENBLAS_NUM_THREADS', 'TMPDIR') if k in os.environ}
    env.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=str(gpu), HF_HUB_OFFLINE='1',
               TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false', PYTHONDONTWRITEBYTECODE='1',
               PYTHONNOUSERSITE='1')
    client = Client()
    left, right = socket.socketpair()
    with left, right:
        left.settimeout(480)
        if checkpoint is None:
            env['PYTHONPATH'] = os.environ['PI_MODULES']
            env.update({k: os.environ[k] for k in ('PI_GATE', 'PI_ASSETS', 'OPENPI_DATA_HOME')})
            args = [pi_worker.__file__, str(right.fileno())]
        else:
            env['PYTHONPATH'] = os.environ.get('Q_MODULES', '')
            args = [str(HERE / 'supervisor.py'), str(right.fileno()), str(checkpoint)]
        proc = client.proc = subprocess.Popen([python, *args], env=env, pass_fds=(right.fileno(),),
                                              stdin=subprocess.DEVNULL)
        right.close()
        try:
            with left.makefile('rwb') as client.io:
                client.info = client.read()
                yield client
                left.shutdown(socket.SHUT_WR)
        finally:
            left.close()
            try:
                rc = proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
        require(rc == 0, 'Unclean worker shutdown')


def run(args):
    import fcntl
    uid = os.getuid()
    gpu = args.gpu
    require(gpu >= 0 and __debug__, 'GPU ordinal and assertions required')
    lock = os.open(f'/tmp/vla-diag-{uid}-gpu{gpu}.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    idle(gpu)
    os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=str(gpu), MUJOCO_GL='egl',
                      PYOPENGL_PLATFORM='egl', __GL_THREADED_OPTIMIZATIONS='0')
    egl = resolve_egl_device(gpu)
    os.environ.update(CUDA_VISIBLE_DEVICES='', MUJOCO_EGL_DEVICE_ID=str(egl))
    from core_spec import CORE_TASKS, assert_seal_compliance
    from run_feasibility_audit import load_task_assets, run_pure_cpu_subprocess_replay
    from auditable_verifier import make_deterministic_env, run_audited_episode
    assert_seal_compliance()
    eps = select_dev(json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes()))
    spec, = [t for t in CORE_TASKS if t.task_name == SOURCE and t.suite_task_index == 3 and t.suite == 'libero_object']
    path, states = load_task_assets(spec)
    state = states[3]
    require(sha(state.tobytes()) == '7092d935260321b438113ae153f346bac7b70b1cfd558cf7320c55b2e599fda4' and
            sha(Path(path).read_bytes()) == '674ceabc400b7b16d46e8eaf678709d4a633235c7e0a80233775044fe38b19b0',
            'Unverified state or task')
    require(sha(Path(os.environ['PI_GATE']).read_bytes()) ==
            '50548b4f93f92c0ab731b0b721e5ee974d071e68bedcdf9ee96b541e800ae07d', 'Pi gate')
    args.out.mkdir(parents=True, exist_ok=False)
    rows, routes = [], []
    idle(gpu)
    with child(gpu, args.pi_python) as pi, child(gpu, args.vlm_python, checkpoint=args.checkpoint) as vlm:
        require(pi.info['gpu'] == vlm.info['gpu'] == 'NVIDIA GeForce RTX 5090' and
                pi.info['torch'] == vlm.info['torch'] == '2.11.0+cu130' and vlm.info['transformers'] == '4.57.6' and
                pi.info['adapter'] == 'e29c856b14f42d04f0f87f5a71156a8ad46b96200d958551405bab2ed25eeff8' and
                pi.info['weights'] == pi_worker.WEIGHTS and vlm.info['prompt_sha256'] == PROMPT_SHA
                and vlm.info['revision'] == PINS['qwen']['revision'] and not vlm.info['simulator_imported'],
                'Runtime mismatch')
        print('Verified', pi.info, vlm.info, flush=True)
        dump(args.out / 'workers.json', [pi.info, vlm.info])
        for ep in eps:
            for arm in ARMS:
                dest = args.out / ep['probe'] / arm
                dest.mkdir(parents=True)
                require(pi.reset(SEED) == 0, 'Stale queue')
                ctrl = Supervisor(arm, pi.step, vlm.query)
                env = make_deterministic_env(path, use_camera=True, gpu_id=egl)
                try:
                    routes.append(attest(gpu, pi, vlm))
                    res = run_audited_episode(env, ep, state, ctrl, c1_shift_xy=ep.get('audited_c1_shift_xy'),
                                              c3_shift_xy=ep.get('audited_c3_shift_xy'), record_actions=True)
                finally:
                    env.close()
                raw, acts = res['_raw_actions'], res['_executed_actions']
                require(raw.shape == acts.shape == (TICKS, 7), 'Bad trajectory shape')
                np.savez(dest / 'actions.npz', raw=raw, executed=acts)
                calls_sha = dump(dest / 'decisions.json', ctrl.calls)
                with tempfile.TemporaryDirectory(dir=dest) as tmp:
                    cpu = run_pure_cpu_subprocess_replay(path, ep, state, acts, res, Path(tmp))
                require(all(cpu[k] for k in ('passed', 'terminal_state_exact', 'score_match', 'handover_match')),
                        'Replay failed')
                row = dict(arm=arm, episode_id=ep['episode_id'], probe=ep['probe'], calls_sha256=calls_sha,
                           cpu=cpu, handover=res['handover_state_sha256'], terminal=res['terminal_state_sha256'],
                           actions_sha256=sha(acts.tobytes()), requested_sha256=sha(raw.tobytes()),
                           counts=ctrl.counts(), score=res['score'], probe_events=res['probe_events'],
                           tools=[c['tool'] for c in ctrl.calls],
                           shadow=[c['shadow']['tool'] for c in ctrl.calls if 'shadow' in c],
                           route=routes[-1], open_ticks=int((acts[:, 6] < 0).sum()),
                           close_ticks=int((acts[:, 6] > 0).sum()))
                dump(dest / 'result.json', row)
                rows.append(row)
                print(ep['probe'], arm, row['counts'], row['score']['strict'], row['probe_events'], flush=True)
    report = dict(formal_n=0, track='development_lockstep', pi=pi.info, vlm=vlm.info,
                  device=dict(cuda=gpu, egl=egl), rows=rows)
    report['summary'] = summarize(report)
    dump(args.out / 'development.json', report)
    print('DONE', report['summary'], flush=True)
    os.close(lock)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--gpu', type=int, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--pi-python', required=True)
    p.add_argument('--vlm-python', required=True)
    p.add_argument('--checkpoint', type=Path, required=True)
    run(p.parse_args())
