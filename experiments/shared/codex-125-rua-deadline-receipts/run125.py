"""Eight CPU control branches and three independent native-prefix checks. No policy."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

import fixtures125 as fx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-031-atlas'))
from bank_audit import encode, need, sha

JOBS = [(w, c) for w in fx.WRITERS for c in fx.PHYSICAL]
COUNTS = (20, 20, 0, 7)*2
PREFIXES = (20, 0, 7)
SCENE = 'main--chocolate_pudding--cream_cheese'


def load(path):
    raw = path.read_bytes().replace(b'\r\n', b'\n')
    value = json.loads(raw)
    need(encode(value)+b'\n' == raw, 'noncanonical evidence')
    return value


def commands(n):
    return np.asarray(fx.actions(), dtype='<f4')[:n]


def check_trace(doc, n, start):
    need(set(doc) == {'commands', 'states'} and doc['commands'] == sha(commands(n).tobytes()), 'command mismatch')
    states = doc['states']
    need(type(states) is list and len(states) == n+1 and states[0] == start and
         all(type(v) is str and re.fullmatch('[0-9a-f]{64}', v) for v in states), 'state sequence')


def verify(doc, pilot=False):
    from policy_smoke import lock
    pin = lock()['cpu'][0][0]['end']
    stack = json.loads((HERE.parent/'codex-031-atlas'/'reset.json').read_bytes())['stack']
    names = PREFIXES[:1] if pilot else PREFIXES
    jobs = JOBS[:1] if pilot else JOBS
    need(set(doc) == {'profile', 'scene', 'init', 'goal', 'stack', 'native', 'branches'} and
         encode([doc[k] for k in ('profile','scene','init','goal','stack')]) ==
         encode([fx.VERSION, SCENE, 0, 'ap', stack]), 'wrong episode or stack')
    refs, rows = doc['native'], doc['branches']
    need(set(refs) == {str(n) for n in names} and len(rows) == len(jobs), 'missing branch or replay')
    for n in names:
        ref = refs[str(n)]
        check_trace(ref, n, pin)
        need(ref['states'] == refs['20']['states'][:n+1], 'different native prefix')
    for i, (w,c) in enumerate(jobs):
        row = rows[i]
        need(encode(row) == encode(dict(control=fx.expected(w,c), native_sha256=sha(encode(refs[str(COUNTS[i])])))),
             'unverified control or native equivalence')
    return dict(branches=len(jobs), physical_ticks=sum(COUNTS[:len(jobs)]), native_prefixes=len(names),
                replay_ticks=sum(names), policy_episodes=0)


def setup(folder):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'explicit CPU isolation required')
    folder.mkdir(parents=True, exist_ok=False)
    import pose_controls as pc
    stack = pc.configure(folder)
    need(stack == pc.prior()['stack'], 'physics stack drift')
    return stack


def state(env):
    return sha(np.asarray(env.get_sim_state(), dtype='<f8').tobytes())


def rollout(folder, n, job=None):
    import pose_controls as pc
    t = pc.request(0, 'ap')
    need(t.scene_id == SCENE, 'unexpected scene')
    folder.mkdir()
    with (folder/'episode.bddl').open('xb') as out:
        out.write(t.scene.compile(t.init, t.goal)[1].encode())
    env = pc.smoke.handover(t, folder, None)
    try:
        history, sent = [state(env)], []

        def step(u):
            need(u.dtype == np.float32 and u.shape == (7,), 'not a raw float32 command')
            sent.append(u.astype('<f4', copy=True).tobytes())
            raw, _, _, _ = env.env.step(u.copy())
            pc.check_sim_healthy(env)
            history.append(state(env))
            return raw

        if job is None:  # Child: no bridge, ticket, clock, grant or primary result.
            control = None
            for row in commands(n):
                step(row)
        else:
            control = fx.exercise(*job, env.env._get_observations(), step)
        need(len(history) == n+1 and history[-1] == state(env) and
             b''.join(sent) == commands(n).tobytes(), 'unexpected physical execution')
        return dict(commands=sha(b''.join(sent)), states=history), control
    finally:
        env.close()


def run(root, mode, pilot_sha=None):
    from native_reset import save
    if mode == 'pilot':
        need(pilot_sha is None, 'unexpected pilot argument')
        stack = setup(root)
        doc = dict(profile=fx.VERSION, scene=SCENE, init=0, goal='ap', stack=stack, native={}, branches=[])
        indices = [0]
    else:
        need(mode == 'finish', 'invalid phase')
        doc = load(root/'pilot.json')
        need(sha(encode(doc)) == pilot_sha, 'unbound pilot')
        verify(doc, pilot=True)
        need(setup(root/'finish') == doc['stack'], 'pilot stack drift')
        indices = range(1, len(JOBS))
    for i in indices:
        n = COUNTS[i]
        folder = root/f'arm-{i}'
        trace, control = rollout(folder, n, JOBS[i])
        save(folder/'primary.json', dict(trace=trace, control=control))
        if str(n) not in doc['native']:
            target = root/f'native-{n}'
            subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), 'native', str(target),
                            '--ticks', str(n)], check=True, timeout=150)
            doc['native'][str(n)] = load(target/'reference.json')
        need(encode(doc['native'][str(n)]) == encode(trace), 'primary/native discrepancy')
        row = dict(control=control, native_sha256=sha(encode(trace)))
        save(folder/'verified.json', row)
        doc['branches'].append(row)
        print('verified', i, *JOBS[i], n, flush=True)
    print(verify(doc, pilot=mode == 'pilot'), sha(encode(doc)))
    save(root/('pilot.json' if mode == 'pilot' else 'evidence.json'), doc)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('pilot', 'finish', 'native'))
    parser.add_argument('root', type=Path)
    parser.add_argument('--ticks', type=int, choices=PREFIXES)
    parser.add_argument('--pilot-sha')
    args = parser.parse_args()
    if args.mode == 'native':
        from native_reset import save
        need(args.ticks in PREFIXES and args.pilot_sha is None, 'missing prefix length')
        setup(args.root)
        result, _ = rollout(args.root/'direct-native', args.ticks)
        save(args.root/'reference.json', result)
    else:
        need(args.ticks is None, 'unexpected prefix override')
        run(args.root, args.mode, args.pilot_sha)
