"""Qualify two freshly constructed Atlas handovers; never execute a policy here.

Run from a trusted source checkout. The archive exercise does not need this module.
Images and simulator paths stay private. This uses native MuJoCo Renderer RGB,
not the historical Linux EGL profile. Cross-platform pixel equality is not assumed.
"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import subprocess
import sys


SCENE = 'kitchen--akita_black_bowl--red_coffee_mug'
REQUEST = 'atlas-transfer-v1--' + SCENE + '--s0--ap'
BDDL = 'c5f50b3fcce50c8b1b3e356bfcb71cde3eba7c80abdf174019299d17161024d1'
SEED = 158341524
STACK = {'mujoco':'3.4.0', 'robosuite':'1.4.1', 'numpy':'1.24.3', 'bddl':'1.0.1'}
SOURCES = {
    'scripts/vla_diag_atlas.py': '2e8c2b139aa96ad9f24cb3a6f7fc383ec3323f896dea16c4e3daae72246c1715',
    'scripts/vla_diag_rua_open_control.py': '258d463fddc3d23ff1b5c5606c87aeefab7622987c721d384a1e1f985dc411be',
    'experiments/shared/codex-031-atlas/native_reset.py': 'b99f06573536f2fd06f6a9a578ec099f8887267120d8087e53b42cddc544ff7f',
    'libero/libero/envs/env_wrapper.py': 'dbcc5e66c03d7d60bc8aff77775cd2c9b5290fba998a6866f35ac7d998bd47ad',
}
VIEWS = ('agentview', 'robot0_eye_in_hand')
SETTINGS = dict(CUDA_VISIBLE_DEVICES='', MUJOCO_GL='glfw', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
                OMP_NUM_THREADS='1', NUMBA_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1')
PROFILE = dict(schema='open-control-local-reset-v1', request=REQUEST, seed=SEED, bddl=BDDL, stack=STACK,
               python='3.10.22', renderer='glfw-native-rgb8-256', views=list(VIEWS), hz=20, neutral=30)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(doc):
    return json.dumps(doc, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def pin(doc):
    return sha256(encode(doc)).hexdigest()


def valid(x):
    return type(x) is str and len(x) == 64 and all(c in '0123456789abcdef' for c in x)


def save(path, doc):
    with path.open('xb') as out:
        out.write(encode(doc) + b'\n')


def read(path):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), 'duplicate JSON key')
        return obj
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def validate(row):
    require(type(row) is dict and set(row) == {'reset', 'captures', 'packet', 'end_after'}, 'reset fields')
    state = row['reset']
    require(type(state) is dict and set(state) == {'trace', 'end', 'mm', 'degrees', 'moving', 'off_surface',
                                                  'contact', 'true_predicates'}, 'missing stability checks')
    require(all(valid(v) for v in (state['trace'], state['end'], row['packet'])) and row['end_after'] == state['end'],
            'invalid or changed state')
    require(all(type(state[k]) in (int, float) and 0 <= state[k] <= 5 for k in ('mm', 'degrees')) and
            all(state[k] == [] for k in ('moving', 'off_surface', 'contact', 'true_predicates')), 'unstable reset')
    shots = row['captures']
    require(type(shots) is list and len(shots) == 2 and encode(shots[0]) == encode(shots[1]), 'same-tick drift')
    shot = shots[0]
    require(type(shot) is dict and set(shot) == set(VIEWS), 'wrong camera names')
    for camera in VIEWS:
        view = shot[camera]
        require(set(view) == {'rgb', 'std'} and valid(view['rgb']) and type(view['std']) in (int, float)
                and math.isfinite(view['std']) and 1 < view['std'] <= 127.5, 'bad image statistics')
    require(shot[VIEWS[0]]['rgb'] != shot[VIEWS[1]]['rgb'], 'duplicate cameras')


def verify(doc, seal):
    require(valid(seal) and pin(doc) == seal and set(doc) == {'profile', 'runs'}
            and encode(doc['profile']) == encode(PROFILE), 'wrong reset commitment')
    runs = doc['runs']
    require(type(runs) is list and len(runs) == 2, 'need both reset records')
    for row in runs:
        validate(row)
    require(encode(runs[0]) == encode(runs[1]), 'process disagreement')
    return dict(seal=seal, starts=1, resets=2, neutral_ticks=60, pairs=4, inputs_equal=True,
                participant_calls=0, score=None)


def environment(work):
    env = dict(os.environ, **SETTINGS, NUMBA_CACHE_DIR=str(work/'numba'), MPLCONFIGDIR=str(work/'mpl'))
    for k in ('MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM', 'ATLAS_POLICY_DEVICE'):
        env.pop(k, None)
    return env


def sources():
    root = Path.cwd().resolve()
    for name, digest in SOURCES.items():
        path = root/name
        require(path.resolve(strict=True) == path and sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
                == digest, 'changed source: '+name)
    return root


def binding():
    require(sys.platform == 'win32' and sys.version.split()[0] == PROFILE['python'] and
            sys.flags.isolated and sys.flags.dont_write_bytecode and
            all(os.environ.get(k) == v for k, v in SETTINGS.items()) and 'MUJOCO_EGL_DEVICE_ID' not in os.environ,
            'not the registered isolated Windows profile')
    require(all(version(k) == v for k, v in STACK.items()), 'software stack mismatch')
    root = sources()
    sys.path[:0] = [str(root/'experiments/shared/codex-031-atlas'), str(root/'scripts'), str(root)]
    import native_reset as native
    import vla_diag_rua_open_control as oc
    scene = native.bank.SCENES[SCENE]
    meta, text = scene.compile(0, 'ap')
    require(meta['seed'] == SEED and meta['request_id'] == REQUEST and meta['bddl_sha256'] == BDDL
            and sha256(text.encode()).hexdigest() == BDDL, 'changed generated input')
    return native, oc, scene, meta, text


def state_digest(env):
    import numpy as np
    state = np.asarray(env.get_sim_state(), dtype='<f8')
    require(np.isfinite(state).all() and not env.sim.data._data.warning.number.any(), 'simulation warning')
    return sha256(state.tobytes()).hexdigest()


def capture(renderer, env, raw):
    import numpy as np
    fresh, stats = dict(raw), {}
    for name in VIEWS:
        renderer.update_scene(env.sim.data._data, camera=name)
        rgb = renderer.render().copy()
        require(rgb.shape == (256, 256, 3) and rgb.dtype == np.uint8, 'invalid RGB stream')
        fresh[name+'_image'] = rgb
        stats[name] = dict(rgb=sha256(rgb.tobytes()).hexdigest(), std=float(rgb.std()))
    return fresh, stats


@contextmanager
def handover(work):
    native, oc, scene, meta, text = binding()
    require(native.configure(work) == STACK, 'configured stack differs')
    import mujoco
    import robosuite
    require(os.environ.get('MUJOCO_GL') == 'glfw' and not robosuite.macros.MUJOCO_GPU_RENDERING,
            'expected offscreen GLFW, not forced EGL')
    path = work/'generated.bddl'
    with path.open('xb') as out:
        out.write(text.encode())
    env = native.engine(path, SEED)
    try:
        state = native.observe(env, scene, SEED)
        require(native.passed(state) and state_digest(env) == state['end'], 'unstable handover')
        require(env.env.parsed_problem['goal_state'] == meta['predicates'], 'wrong requested goal')
        with mujoco.Renderer(env.sim.model._model, height=256, width=256) as renderer:
            shots, packets = [], []
            for _ in range(2):
                fresh, shot = capture(renderer, env, env.env._get_observations())
                shots.append(shot)
                packets.append(oc.observe(meta['instruction'], fresh).digest())
                require(state_digest(env) == state['end'], 'render altered state')
            require(packets[0] == packets[1], 'proprioception changed')
            row = dict(reset=state, captures=shots, packet=packets[0], end_after=state_digest(env))
            validate(row)
            yield row, env, renderer, fresh, meta
    finally:
        env.close()


def measure(work):
    sources()
    work.mkdir(mode=0o700, exist_ok=False)
    save(work/'reserved.json', PROFILE)
    runs = []
    for i in range(2):
        unit = work/str(i)
        with (work/f'{i}.log').open('xb') as log:
            subprocess.run([sys.executable, '-B', '-I', str(Path(__file__).resolve()), '--child', str(unit)],
                           env=environment(unit), stdout=log, stderr=subprocess.STDOUT, timeout=180, check=True)
        row = read(unit/'row.json')
        validate(row)
        runs.append(row)
    doc = dict(profile=PROFILE, runs=runs)
    report = verify(doc, pin(doc))
    save(work/'paired.json', doc)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--measure', type=Path, help='fresh private output folder; two subprocesses')
    mode.add_argument('--verify', type=Path, help='recheck published summaries without a simulator')
    mode.add_argument('--child', type=Path, help=argparse.SUPPRESS)
    cli.add_argument('--pin')
    args = cli.parse_args()
    if args.verify is not None:
        report = verify(read(args.verify), args.pin)
    elif args.child is not None:
        work = args.child.resolve()
        require(work.name in ('0', '1') and read(work.parent/'reserved.json') == PROFILE, 'wrong reservation')
        work.mkdir(mode=0o700, exist_ok=False)
        with handover(work) as (row, *_):
            pass
        save(work/'row.json', row)
        return
    else:
        report = measure(args.measure.resolve())
    print(encode(report).decode('ascii'))


if __name__ == '__main__':
    main()
