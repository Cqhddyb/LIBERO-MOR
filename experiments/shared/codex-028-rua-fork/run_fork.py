"""Run exactly one two-init development shard. The scorer never supplies control inputs."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import numpy as np

from routing import (Fork, HERE, MENU_SHA, PROMPT_SHA, SEED, SOURCES, TICKS, TOOLS, ask, grid,
                     other, queries, require, sha)
from run_dev import Client, attest, child, dump, idle
from expansion_contract import PINS, resolve_egl_device
import pi_worker
from auditable_verifier import (FourSuiteFingerMonitor, eval_predicate_conjunction,
    make_deterministic_env, run_audited_episode, score_episode_events, state_sha256)

FILES = {
    3: ('358b7781437e412c67d6a7648c1c28796b6b1bf117a25e61316cb8dfeb940e5b',
        'ef3466ffad734754dc40eba1f6f5712e37aa46b9692c595e0da34f16d3a0c668',
        '3e49f03083abbbd947b9cf8d36193a508c65e7ea2da641cf1dc7682a72328a5c',
        '37a6335a9df3d3d5a8fa5a41f6ddfb9097309c755a561166b5d4557ada91bf1f'),
    4: ('c6812d6c988be830412aa6fc4801af04d60f8c4565d2625763b6a0f2b843a87f',
        '7c1819725af8d08988078d6efb98ddb6dbefadb2e6d20df4ed23a2074f4d9ed1',
        '6de861c585c961b030f8fb95277f91eaadb51aedb540fd69cdbd61bdfb60516d',
        '55df5a569d33d371cf7f349c21dce75bdaa71b16ca79a9cdeb49660d2d09a786')}


def assets(idx):
    from core_spec import CORE_TASKS, assert_seal_compliance
    from libero.libero import get_libero_path
    from run_feasibility_audit import load_task_assets
    assert_seal_compliance()
    spec, = [t for t in CORE_TASKS if t.task_uid == SOURCES[idx] and t.suite == 'libero_goal'
             and t.suite_task_index == idx and t.task_name == 'put_the_bowl_on_the_'+TOOLS[idx-3].lower()]
    bddl = Path(get_libero_path('bddl_files')) / spec.suite / (spec.task_name+'.bddl')
    init = Path(get_libero_path('init_states')) / spec.suite / (spec.task_name+'.pruned_init')
    require((sha(bddl.read_bytes()), sha(init.read_bytes())) == FILES[idx][:2], 'Task assets changed')
    path, states = load_task_assets(spec)
    require(Path(path) == bddl and tuple(sha(states[i].tobytes()) for i in (3, 4)) == FILES[idx][2:], 'States')
    return path, states


@contextmanager
def router(gpu, python, checkpoint):
    env = {k: os.environ[k] for k in ('HOME', 'PATH', 'LD_LIBRARY_PATH', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS',
                                     'OPENBLAS_NUM_THREADS', 'TMPDIR') if k in os.environ}
    env.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=str(gpu), HF_HUB_OFFLINE='1',
               TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false', PYTHONDONTWRITEBYTECODE='1',
               PYTHONNOUSERSITE='1', PYTHONPATH=os.environ.get('Q_MODULES', ''))
    client = Client()
    left, right = socket.socketpair()
    with left, right:
        left.settimeout(480)
        args = [python, str(HERE/'routing.py'), str(right.fileno()), str(checkpoint)]
        proc = client.proc = subprocess.Popen(args, env=env, pass_fds=(right.fileno(),), stdin=subprocess.DEVNULL)
        right.close()
        try:
            with left.makefile('rwb') as client.io:
                client.info = client.read()
                yield client
        finally:
            left.close()
            try:
                rc = proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
        require(rc == 0, 'Unclean worker shutdown')


def horizontal(env):
    # MuJoCo +X projects to the right in raw pixels; camera_pair rotates both frames by 180 degrees.
    model, data = env.sim.model._model, env.sim.data._data
    cam = model.camera('agentview').id
    def column(body):
        point = data.xpos[model.body(body+'_main').id]
        x, _, z = (point-data.cam_xpos[cam]) @ data.cam_xmat[cam].reshape(3, 3)
        require(z < 0, 'Behind the camera')
        return round(float(127.5 + 128 * x / (z * np.tan(np.deg2rad(model.cam_fovy[cam]/2)))), 4)
    return [column('plate_1'), column('flat_stove_1')]


def measure(path, state, site, policy, egl=None):
    """Read both predicates on the same steps, independent of which skill was issued."""
    env = make_deterministic_env(path, use_camera=egl is not None, gpu_id=egl or 0)
    try:
        contacts, goals = [], {tool: [] for tool in TOOLS}
        checkpoint = {}
        monitor = FourSuiteFingerMonitor(env, ('akita_black_bowl_1',))
        def record(k):
            mask, _ = monitor.observe(k)
            contacts.append(mask)
            for tool in TOOLS:
                goals[tool].append(eval_predicate_conjunction(env, site['goals'][tool]['goal_predicates']))
            if k == site['t']:
                checkpoint.update(state=state_sha256(env.get_sim_state()),
                                  contact=[c.get('akita_black_bowl_1', 0) for c in contacts[-3:]])
                if site['case'] == 'spatial':
                    checkpoint['columns'] = horizontal(env)
        def step(obs):
            if obs['steps']:
                record(obs['steps'])  # after previous env.step + sim.forward, before next action
            return policy(obs)
        result = run_audited_episode(env, site['ep'], state, step, record_actions=True)
        record(TICKS)
        require(len(contacts) == TICKS, 'Incomplete contacts')
        scores = {}
        for tool, spec in site['goals'].items():
            score = score_episode_events(goals[tool], contacts, primary_targets=spec['primary_targets'],
                                         allowed_receivers=spec['allowed_receivers'])
            if tool == site['base']:
                require(score == result['score'], 'Native scorer mismatch')
            scores[tool] = {k: v for k, v in score.items() if k not in ('terminal_contact_steps', 'terminal_disallowed')}
        traces = json.dumps([contacts, goals], sort_keys=True).encode()
        row = dict(spot=checkpoint, handover=result['handover_state_sha256'], terminal=result['terminal_state_sha256'],
                   scores=scores, trace_sha=sha(traces), events=result['probe_events'],
                   executed=sha(result['_executed_actions'].tobytes()))
        return row, result['_raw_actions'], result['_executed_actions']
    finally:
        env.close()


def replay(key, dest):
    require(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'Expected CPU replay')
    site = grid()[key]
    path, states = assets(site['idx'])
    with np.load(dest / 'actions.npz', allow_pickle=False) as z:
        a = z['executed']
    row, _, b = measure(path, states[site['init']], site, lambda obs: a[obs['steps']])
    require(np.array_equal(a, b), 'Replay action mismatch')
    dump(dest/'cpu.json', row)


def check_actions(site, row, raw, executed):
    for a in (raw, executed):
        require(a.shape == (TICKS, 7) and a.dtype == np.float32 and np.isfinite(a).all() and abs(a).max() <= 1,
                'Invalid actions')
    expected = raw.copy()
    e = row['events']
    if e.get('c3b_triggered'):
        k = e['c3b_trigger_step']
        require(site['case'] == 'slip' and 1 <= k <= TICKS, 'Unexpected slip')
        expected[k:k+15, 6] = -1.
    require(np.array_equal(executed, expected) and sha(executed.tobytes()) == row['executed'], 'Grip override')
    return dict(raw=sha(raw.tobytes()), raw_prefix=sha(raw[:site['t']].tobytes()),
                prefix=sha(executed[:site['t']].tobytes()))


def branch(gpu, egl, pi, vlm, path, state, key, site, root, force=None):
    dest = root / ('online' if force is None else 'opposite')
    dest.mkdir()
    require(pi.reset(SEED) == 0, 'Stale pi queue')
    ctrl = Fork(site, pi.step, vlm.query, force)
    def step(obs):
        if obs['steps'] == 0:
            attest(gpu, pi, vlm)
        return ctrl(obs)
    row, raw, executed = measure(path, state, site, step, egl)
    require(ctrl.n == TICKS and ctrl.skills == [site['base']]*(site['t']//5)+[ctrl.choice]*((TICKS-site['t'])//5),
            'Incorrect skill trajectory')
    checks = check_actions(site, row, raw, executed)
    np.savez(dest/'actions.npz', raw=raw, executed=executed)
    dump(dest/'gpu.json', row)
    dump(dest/'skills.json', ctrl.skills)
    np.save(dest/'rgb.npy', ctrl.rgb, allow_pickle=False)
    subprocess.run([sys.executable, __file__, 'replay', key, str(dest)], check=True,
                   env=dict(os.environ, CUDA_VISIBLE_DEVICES=''))
    require(json.loads((dest/'cpu.json').read_bytes()) == row, 'CPU mismatch')
    row.update(**checks, skill=ctrl.choice, rgb=sha(ctrl.rgb.tobytes()), cpu_exact=True, same_device=True)
    print('Verified', key, dest.name, ctrl.choice, flush=True)
    return row, ctrl


def run(args):
    import fcntl
    gpu = args.gpu
    require(gpu >= 0 and __debug__, 'Invalid GPU or disabled assertions')
    lock = os.open(f'/tmp/vla-diag-{os.getuid()}-gpu{gpu}.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    idle(gpu)
    os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=str(gpu), MUJOCO_GL='egl',
                      PYOPENGL_PLATFORM='egl', __GL_THREADED_OPTIMIZATIONS='0')
    egl = resolve_egl_device(gpu)
    os.environ.update(CUDA_VISIBLE_DEVICES='', MUJOCO_EGL_DEVICE_ID=str(egl))
    sites = grid()
    path, states = assets(args.source)
    require(sha(Path(os.environ['PI_GATE']).read_bytes()) ==
            '50548b4f93f92c0ab731b0b721e5ee974d071e68bedcdf9ee96b541e800ae07d', 'Pi gate')
    args.out.mkdir(parents=True, exist_ok=False)
    idle(gpu)
    with child(gpu, args.pi_python) as pi, router(gpu, args.vlm_python, args.checkpoint) as vlm:
        require(pi.info['gpu'] == vlm.info['gpu'] == 'NVIDIA GeForce RTX 5090' and
                pi.info['torch'] == vlm.info['torch'] == '2.11.0+cu130' and vlm.info['transformers'] == '4.57.6' and
                pi.info['adapter'] == 'e29c856b14f42d04f0f87f5a71156a8ad46b96200d958551405bab2ed25eeff8' and
                pi.info['weights'] == pi_worker.WEIGHTS and vlm.info['prompt_sha256'] == PROMPT_SHA
                and vlm.info['revision'] == PINS['qwen']['revision'] and not vlm.info['simulator_imported'], 'Runtime')
        dump(args.out/'workers.json', dict(pi=pi.info, vlm=vlm.info, menu=MENU_SHA))
        print('Workers ready', flush=True)
        for key, site in sites.items():
            if site['idx'] != args.source:
                continue
            root = args.out/key
            root.mkdir()
            opts = (gpu, egl, pi, vlm, path, states[site['init']], key, site, root)
            first, ctrl = branch(*opts)
            calls = [ctrl.call] + [ask(vlm.query, ctrl.rgb, *q) for q in queries(site['case'])
                                   if q != (site['primary'], False, False)]
            dump(root/'calls.json', calls)
            second, _ = branch(*opts, force=other(first['skill']))
            require(all(first[k] == second[k] for k in ('handover', 'prefix', 'raw_prefix', 'rgb', 'spot')),
                    'Unmatched branch prefix')
            dump(root/'pair.json', dict(online=first, opposite=second))
    os.close(lock)
    print('DONE', args.source, flush=True)


if __name__ == '__main__':
    if sys.argv[1:2] == ['replay']:
        replay(sys.argv[2], Path(sys.argv[3]))
    else:
        p = argparse.ArgumentParser()
        p.add_argument('--gpu', type=int, required=True)
        p.add_argument('--source', type=int, choices=SOURCES, required=True)
        p.add_argument('--out', type=Path, required=True)
        p.add_argument('--pi-python', required=True)
        p.add_argument('--vlm-python', required=True)
        p.add_argument('--checkpoint', type=Path, required=True)
        run(p.parse_args())
