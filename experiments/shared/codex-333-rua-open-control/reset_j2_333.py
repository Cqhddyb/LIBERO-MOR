"""Short-path admission and independent handovers for the Atlas living-room J2 comparison."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reset333 as reset
from reset333 import encode, pin, require, read, save, valid

SCENE = 'living--akita_black_bowl--red_coffee_mug'
GOAL = 'br'
TEXT = 'put the red coffee mug in the basket'
SEED = 35152353
BDDL = '8dcf0c23111a500fcd40e28eb444578eee0785773d79e2ba92af6a940751a65e'
REQUEST = 'atlas-transfer-v1--'+SCENE+'--s0--'+GOAL
PROFILE = dict(reset.PROFILE, schema='rua-j2-reset-v1', request=REQUEST, bddl=BDDL, seed=SEED)
LENGTHS = (220, 259, 260, 264)


def cache_guard(path):
    # Budget for the name-derived subdirectory, index, and random temporary suffix.
    units = len(str(path.resolve()).encode('utf-16-le'))//2
    require(units <= 110, 'cache root too long before issuance')
    return units


def environment(path):
    env = reset.environment(path)
    for key in ('NUMBA_CACHE_DIR', 'MPLCONFIGDIR'):
        cache_guard(Path(env[key]))
    return env


def probe(folder):
    folder.mkdir(exist_ok=False)
    require(folder.is_dir() and str(folder).isascii(), 'need simple path for absolute length test')
    results = []
    for n in LENGTHS:
        p = folder / ('x'*(n-len(str(folder))-1))
        require(len(str(p)) == n and len(p.name) < 255, 'length test setup')
        try:
            with p.open('xb') as fp:
                fp.write(b'1')
            require(p.read_bytes() == b'1', 'short write')
            result = 'ok'
        except OSError as exc:
            result = type(exc).__name__
        results.append([n, result])
    return results


def check_lengths(results):
    require(type(results) is list and len(results) == 4 and all(
        type(row) is list and len(row) == 2 and row[0] == n and row[1] in ('ok', 'FileNotFoundError', 'OSError')
        for row, n in zip(results, LENGTHS, strict=True)) and results[0][1] == 'ok', 'missing path preflight')


def profile():
    require(sys.platform == 'win32' and sys.version.split()[0] == PROFILE['python'] and sys.flags.isolated
            and sys.flags.dont_write_bytecode and all(version(k) == v for k, v in reset.STACK.items()),
            'not the registered local profile')
    root = reset.sources()
    sys.path[:0] = [str(root/'experiments/shared/codex-031-atlas'), str(root/'scripts'), str(root)]
    import native_reset as native
    import vla_diag_rua_open_control as oc
    scene = native.bank.SCENES[SCENE]
    meta, text = scene.compile(0, GOAL)
    require(meta['seed'] == SEED and meta['request_id'] == REQUEST and meta['instruction'] == TEXT and
            meta['bddl_sha256'] == BDDL and sha256(text.encode()).hexdigest() == BDDL, 'unknown request')
    return native, oc, scene, meta, text


@contextmanager
def handover(work):
    expected = environment(work)
    require(all(os.environ.get(k) == expected[k] for k in (*reset.SETTINGS, 'NUMBA_CACHE_DIR', 'MPLCONFIGDIR'))
            and not any(k in os.environ for k in ('MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM',
                                                   'ATLAS_POLICY_DEVICE')), 'unregistered runtime')
    native, oc, scene, meta, text = profile()
    require(native.configure(work) == reset.STACK, 'changed stack')
    import mujoco
    import robosuite
    require(os.environ.get('MUJOCO_GL') == 'glfw' and not robosuite.macros.MUJOCO_GPU_RENDERING,
            'wrong renderer')
    path = work/'generated.bddl'
    with path.open('xb') as out:
        out.write(text.encode())
    env = native.engine(path, SEED)
    try:
        state = native.observe(env, scene, SEED)
        require(native.passed(state) and reset.state_digest(env) == state['end'] and
                env.env.parsed_problem['goal_state'] == meta['predicates'], 'unstable or incorrect start')
        with mujoco.Renderer(env.sim.model._model, height=256, width=256) as renderer:
            shots, packets = [], []
            for _ in range(2):
                fresh, stats = reset.capture(renderer, env, env.env._get_observations())
                shots.append(stats)
                packets.append(oc.observe(TEXT, fresh).digest())
                require(reset.state_digest(env) == state['end'], 'camera changed state')
            require(packets[0] == packets[1], 'input drift')
            row = dict(reset=state, captures=shots, packet=packets[0], end_after=reset.state_digest(env))
            reset.validate(row)
            require(any((work/'numba').rglob('*.nbi')), 'missing independent JIT index')
            yield row, env, renderer, fresh
    finally:
        env.close()


def verify(doc, seal):
    require(valid(seal) and pin(doc) == seal and set(doc) == {'profile', 'paths', 'runs', 'cache_units'} and
            encode(doc['profile']) == encode(PROFILE), 'wrong living-room commitment')
    check_lengths(doc['paths'])
    require(type(doc['cache_units']) is int and 0 < doc['cache_units'] <= 110, 'cache guard')
    rows = doc['runs']
    require(type(rows) is list and len(rows) == 2 and encode(rows[0]) == encode(rows[1]), 'different processes')
    for row in rows:
        reset.validate(row)
    return dict(seal=seal, paths=doc['paths'], resets=2, neutral_ticks=60, pairs=4, participant_calls=0, score=None)


def qualify(root):
    profile()
    units = [root/str(i) for i in range(2)]
    envs = [environment(unit) for unit in units]
    root.mkdir(exist_ok=False)
    save(root/'reserved.json', PROFILE)
    paths = probe(root/'check')
    save(root/'lengths.json', paths)
    check_lengths(paths)
    print('path checks', paths, flush=True)
    runs = []
    for unit, settings in zip(units, envs, strict=True):
        with (root/(unit.name+'.log')).open('xb') as out:
            subprocess.run([sys.executable, '-B', '-I', str(Path(__file__).resolve()), '--child', str(unit)],
                           env=settings, stdout=out, stderr=subprocess.STDOUT, check=True, timeout=200)
        runs.append(read(unit/'start.json'))
    doc = dict(profile=PROFILE, paths=paths, runs=runs, cache_units=max(cache_guard(u/'numba') for u in units))
    report = verify(doc, pin(doc))
    save(root/'paired.json', doc)
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify', type=Path)
    mode.add_argument('--qualify', type=Path, help='newly authorized starts only, not verification')
    mode.add_argument('--child', type=Path, help=argparse.SUPPRESS)
    cli.add_argument('--seal')
    args = cli.parse_args()
    if args.child:
        work = args.child.resolve()
        require(work.name in ('0', '1') and read(work.parent/'reserved.json') == PROFILE, 'wrong reservation')
        check_lengths(read(work.parent/'lengths.json'))
        work.mkdir(exist_ok=False)
        with handover(work) as (row, *_):
            pass
        save(work/'start.json', row)
    else:
        result = verify(read(args.verify), args.seal) if args.verify else qualify(args.qualify.resolve())
        print(encode(result).decode('ascii'))
