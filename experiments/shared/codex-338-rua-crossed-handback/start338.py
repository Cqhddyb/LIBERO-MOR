"""Qualify four generated handovers. No action model or historical task replay."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from select338 import (HERE, ROOT, DATA, SCHEMA, TAGS, oc, paths, reset, pin, screen, atlas,
                       encode, save, read, require, valid, donors, parameters)

ROSTER = 'cc97fb7d995e16c4d1c40f465baa4259ff8b95d425367765040f3c4401799311'
FIT = '64b919ccb0ecb5604d585f3adc3f621cbb8fae7aa82bcec038c04a5802fb51a1'


def profile():
    require(pin(screen()) == ROSTER and encode(screen()) == encode(read(HERE/'roster.json')), 'changed roster')
    return dict(schema=SCHEMA, roster=ROSTER, fit=FIT, neutral=30, hz=20, stack=reset.STACK,
                python=reset.PROFILE['python'], renderer=reset.PROFILE['renderer'])


@contextmanager
def handover(work, tag):
    envvars = paths.environment(work)
    require(all(os.environ.get(k) == envvars[k] for k in (*reset.SETTINGS, 'NUMBA_CACHE_DIR', 'MPLCONFIGDIR'))
            and all(k not in os.environ for k in ('PYOPENGL_PLATFORM','MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE')),
            'runtime isolation')
    require(sys.platform == 'win32' and sys.version.split()[0] == reset.PROFILE['python']
            and sys.flags.isolated and sys.flags.dont_write_bytecode, 'acquisition runtime')
    reset.sources()
    sys.path[:0] = [str(DATA), str(ROOT)]
    import native_reset as native
    scene = native.bank.SCENES[screen()['test']]
    meta, text = scene.compile(int(tag[0]),'a'+tag[1])
    require(encode(meta) == encode(screen()['requests'][tag]), 'unknown task')
    require(native.configure(work) == reset.STACK, 'configured stack differs')
    import mujoco
    import robosuite
    require(not robosuite.macros.MUJOCO_GPU_RENDERING, 'unexpected EGL')
    path = work/'generated.bddl'
    with path.open('xb') as out:
        out.write(text.encode())
    env = native.engine(path, meta['seed'])
    try:
        state = native.observe(env, scene, meta['seed'])
        checks = dict(stable=native.passed(state), state_equal=reset.state_digest(env) == state['end'],
                      predicates=env.env.parsed_problem['goal_state'] == meta['predicates'],
                      historical=encode(state) == encode(screen()['baselines'][tag[0]]))
        save(work/'checks.json', dict(checks=checks, state=state))
        require(all(checks.values()), 'failed handover: '+str([k for k,v in checks.items() if not v]))
        with mujoco.Renderer(env.sim.model._model, height=256, width=256) as renderer:
            shots, packets = [], []
            for _ in range(2):
                fresh, stats = reset.capture(renderer, env, env.env._get_observations())
                shots.append(stats)
                packets.append(oc.observe(meta['instruction'], fresh).digest())
                require(reset.state_digest(env) == state['end'], 'state changed')
            require(packets[0] == packets[1] and any((work/'numba').rglob('*.nbi')), 'drift or missing JIT')
            row = dict(reset=state, captures=shots, packet=packets[0], end_after=state['end'])
            reset.validate(row)
            yield row, env, renderer, fresh
    finally:
        env.close()


def verify(doc, seal):
    require(valid(seal) and pin(doc) == seal and set(doc) == {'profile','runs','fit'}
            and encode(doc['profile']) == encode(profile()) and pin(doc['fit']) == FIT, 'wrong reset study')
    for goal, row in donors().items():
        model = doc['fit'][goal]
        require(model['key'] == row['key'] and model['commands'] == row['commands'], 'unknown donor')
    runs = doc['runs']
    require(type(runs) is dict and set(runs) == set(TAGS), 'missing handover')
    for tag, row in runs.items():
        reset.validate(row)
        require(encode(row['reset']) == encode(screen()['baselines'][tag[0]]), 'not the screened reset')
    for i in ('0','2'):
        a,b = runs[i+'p'], runs[i+'r']
        require(all(encode(a[k]) == encode(b[k]) for k in ('reset','captures','end_after')) and
                a['packet'] != b['packet'], 'not a matched request')
    require(runs['0p']['reset']['end'] != runs['2p']['reset']['end'] and
            runs['0p']['captures'][0]['agentview']['rgb'] != runs['2p']['captures'][0]['agentview']['rgb'],
            'unchanged layout')
    return dict(resets=4, starts=2, paired_instructions=2, neutral_ticks=120, pairs=8, seal=seal, score=None)


def qualify(folder, source):
    _, fit = parameters(source)
    require(pin(fit) == FIT, 'fit fingerprint')
    for tag in TAGS:
        paths.environment(folder/tag)
    folder.mkdir(mode=0o700, exist_ok=False)
    save(folder/'qualification.json', profile())
    doc = dict(profile=profile(), runs={}, fit=fit)
    for tag in TAGS:
        work = folder/tag
        with (folder/(tag+'.log')).open('xb') as log:
            subprocess.run([sys.executable, '-B', '-I', str(HERE/'start338.py'), '--child', str(work)],
                           env=paths.environment(work), stdout=log, stderr=subprocess.STDOUT, timeout=240, check=True)
        doc['runs'][tag] = read(work/'start.json')
        print('qualified', tag, flush=True)
    report = verify(doc, pin(doc))
    save(folder/'starts.json', doc)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--qualify', type=Path, help='newly authorized acquisition only')
    mode.add_argument('--child', type=Path, help=argparse.SUPPRESS)
    mode.add_argument('--verify', type=Path)
    cli.add_argument('--source', type=Path)
    cli.add_argument('--seal')
    args = cli.parse_args()
    if args.verify:
        print(encode(verify(read(args.verify), args.seal)).decode())
    elif args.child:
        work = args.child.resolve()
        require(work.name in TAGS and read(work.parent/'qualification.json') == profile(), 'reservation')
        work.mkdir(exist_ok=False)
        with handover(work, work.name) as (row, *_):
            save(work/'start.json', row)
    else:
        require(args.source and sys.flags.isolated and sys.flags.dont_write_bytecode, 'source and isolation')
        print(encode(qualify(args.qualify.resolve(), args.source.resolve())).decode())


if __name__ == '__main__':
    main()
