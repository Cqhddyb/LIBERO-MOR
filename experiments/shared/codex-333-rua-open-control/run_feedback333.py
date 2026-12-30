"""One trusted, generated Atlas control quartet. Read feedback333.py for offline verification.

Run only for a new authorized acquisition. Never run acquisition as verification.
There is no resume path. One independent online and one replay process per arm.
"""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from time import get_clock_info, perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedback333 as f
from feedback333 import HERE, oc, reset, require, pin, encode
from reset333 import read, save

SOURCES = {
    'scripts/vla_diag_atlas_session.py': 'cfe6528007f2c68792924633bf27dab933e52ca2690b2d383780ab5f7dc577c7',
    'scripts/vla_diag_atlas_metrics.py': 'b97e190e1f02f02e42bbd01c46bf283e0cae2bf0e4d21edaab111de86bb966d0',
    'experiments/shared/vla-diag-four-suite-core-probes/auditable_verifier.py':
        'bf74ef7dafe32dc881df4cafc397df5d81f44d941c64d2a8df08b971af0c10bc',
    'scripts/vla_diag_rua_deadline.py': 'fb4f840ccd81ce11aa2b496c816a2bb5d089e959501b5b1012ccad2240497010',
    'scripts/vla_diag_rua_hybrid.py': 'a1918a73dff8af3ae1ae6b184948f113fe35eb8d4c4aba0f65e3c0fa1e617e35',
    'scripts/vla_diag_atlas_rua.py': 'd13b38b5a50047c9af84294b678bdca55e12961d1ecf2b578a01826da121b8f8',
    'experiments/shared/codex-022/bridge_v2.py': 'd2e086947c738ed78956647f3da7bff51d95515a3d0a73d53b7167020d841040',
}


def digest(path):
    require(path.resolve(strict=True) == path, 'unexpected source')
    return sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def contract():
    clock = get_clock_info('perf_counter')
    require(clock.monotonic and not clock.adjustable and clock.resolution <= 1e-6, 'coarse wall clock')
    root = reset.sources()
    for name, stamp in SOURCES.items():
        require(digest(root/name) == stamp, 'source changed: '+name)
    require(digest(HERE/'reset333.py') == '4f7db4b1f3f57764e0a199aa0cbd24e5e5e721600dd251dbe0f50f8eabd2127b',
            'unexpected reset code')
    f.baseline()
    return dict(registration=f.enrollment(), reset=f.RESET_SEAL,
                sources={name:digest(HERE/name) for name in ('run_feedback333.py', 'feedback333.py')})


def control(work, arm, env, renderer, initial, sim, trial):
    rec = sim.TransferRecorder(env, trial.scene_id, trial.goal, oc.TICKS)
    target = sim.bank.inst(trial.scene.assignments(trial.goal)[0][0])
    states, positions, window, charges = [], [], [], []

    def view(raw):
        tick = len(states)

        def capture():
            require(len(states) == tick == len(charges)*oc.CHUNK, 'stale or duplicate camera pair')
            before = reset.state_digest(env)
            a = perf_counter_ns()
            fresh, stats = reset.capture(renderer, env, raw)
            charges.append(perf_counter_ns()-a)
            require(before == reset.state_digest(env) and all(v['std'] > 1 for v in stats.values())
                    and len({v['rgb'] for v in stats.values()}) == 2, 'camera integrity')
            return fresh
        return f.DecisionView(raw, capture)

    def step(action):
        raw, _, _, _ = env.env.step(action)
        sim.check_sim_healthy(env)
        states.append(reset.state_digest(env))
        positions.append(raw['robot0_eef_pos'].tolist())
        if len(states) > oc.TICKS-10:
            window.append(sim.atom_codes(env, rec, trial.scene))
        rec.tick(float(action[-1]))
        return view(raw)

    try:
        tape, wire = oc.execute(work.parent.parent, f.enrollment(), arm, trial.prompt, view(initial), step,
                                f.Servo(True), f.Servo(False), clock=perf_counter_ns)
    except oc.Interrupted as exc:
        save(work/'interrupted.json', exc.record)
        raise
    with (work/'tape.npy').open('xb') as out:
        np.save(out, tape, allow_pickle=False)
    process = rec.finish()
    process.pop('clock')  # Transport meters include both calls and rendering; do not double charge.
    poses = rec.poses[target]
    before = dict(touched=any(target in names for names in rec.robot_touch[:10]),
                  grasped=any(t <= 10 for t in process['stable_grips'][target]),
                  lifted_30mm=bool(max(row[2]-poses[0][2] for row in poses[1:11]) >= .03))
    physical = dict(process=process, endpoint=sim.terminal_readout(window, None), pretrigger=before,
                    commands_sha256=sha256(tape.astype('<f4').tobytes()).hexdigest(),
                    states_sha256=pin(states), end=states[-1], actuation=None)
    save(work/'positions.json', positions)
    save(work/'wire.json', wire)
    save(work/'charges.json', charges)
    return f.evidence(physical, states, positions, tape)


class Tee:
    """Read out measured positions from replay step results, without patching the engine."""
    def __init__(self, source):
        self.source = source
        self.xyz = []

    def __getattr__(self, key):
        return getattr(self.source, key)

    def step(self, action):
        out = self.source.step(action)
        self.xyz.append(out[0]['robot0_eef_pos'].tolist())
        return out


def replay(work, env, sim, trial):
    online = work.parent/'online'
    tape = np.load(online/'tape.npy', allow_pickle=False)
    wrapper = Tee(env)
    wrapper.env = Tee(env.env)
    actions, physical, detail, policy = sim.episode(wrapper, trial, oc.TICKS, replay=tape)
    require(policy is None and tape.tobytes() == actions.tobytes(), 'replay commands')
    positions = wrapper.env.xyz
    result = f.evidence(physical, detail['states'], positions, actions)
    save(work/'positions.json', positions)
    require(encode(positions) == encode(read(online/'positions.json')) and
            encode(result) == encode(read(online/'result.json')), 'independent replay mismatch')
    return result


def child(root, arm, phase, spec):
    key = oc.trial_key(spec['registration'], arm)
    path = root/key
    require(read(root/'reserved.json') == spec and read(path/'issued.json') == dict(key=key, arm=arm),
            'missing reservation')
    work = path/phase
    work.mkdir(exist_ok=False)
    save(work/'entered.json', dict(phase=phase, arm=arm, key=key))
    if phase == 'replay':
        require((root/(key+'.spent')).is_file() and (path/'online/result.json').is_file(), 'missing online')
    with reset.handover(work) as (row, env, renderer, initial, meta):
        require(encode(row) == encode(f.baseline()) and meta['instruction'] == f.TEXT, 'not qualified handover')
        save(work/'qualified.json', row)
        import vla_diag_atlas_session as sim
        trial = sim.Trial(reset.SCENE, 0, 'ap')
        require(trial.prompt == f.TEXT, 'wrong instruction')
        if phase == 'online':
            result = control(work, arm, env, renderer, initial, sim, trial)
        else:
            result = replay(work, env, sim, trial)
    save(work/'result.json', result)


def measure(root, spec):
    root.mkdir(mode=0o700, exist_ok=False)
    save(root/'reserved.json', spec)
    reg = spec['registration']
    doc = dict(schema=f.CHECK, wire=dict(registration=reg, arms=[]), physics={}, distance_nm={})
    paths = {}
    for arm in oc.order(reg['index']):
        key = oc.trial_key(reg, arm)
        path = root/key
        path.mkdir(exist_ok=False)
        save(path/'issued.json', dict(key=key, arm=arm))
        for phase in ('online', 'replay'):
            with (path/(phase+'.log')).open('xb') as log:
                subprocess.run([sys.executable, '-B', '-I', str(HERE/'run_feedback333.py'), '--child', str(root),
                                '--arm', arm, '--phase', phase, '--contract', pin(spec)],
                               env=reset.environment(path/phase), stdout=log, stderr=subprocess.STDOUT,
                               timeout=360, check=True)
            print(arm, phase, 'closed', flush=True)
        online = path/'online'
        wire = read(online/'wire.json')
        oc.audit_arm(reg, wire)
        require(wire['arm'] == arm and wire['key'] == key and read(root/(key+'.spent')) ==
                dict(key=key, arm=arm, plan=pin(reg)), 'wrong arm')
        doc['wire']['arms'].append(wire)
        row = dict(online=read(online/'result.json'), replay=pin(read(path/'replay/result.json')),
                   capture_ns=read(online/'charges.json'), initial_packet=read(online/'qualified.json')['packet'],
                   reset=f.RESET_SEAL)
        f.component(wire, row, f.baseline()['packet'])
        doc['physics'][arm] = row
        positions = read(online/'positions.json')
        for earlier, left in paths.items():
            doc['distance_nm'][earlier+'__'+arm] = f.separation(left, positions)
        paths[arm] = positions
    seal = pin(doc)
    card = f.verify(doc, seal)
    with (root/'feedback.json.gz').open('xb') as out:
        out.write(gzip.compress(encode(doc)+b'\n', mtime=0))
    save(root/'card.json', card)
    print('complete', seal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='check sources only; never starts the simulator')
    mode.add_argument('--measure', type=Path)
    mode.add_argument('--child', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--contract')
    parser.add_argument('--arm', choices=oc.ARMS, help=argparse.SUPPRESS)
    parser.add_argument('--phase', choices=('online', 'replay'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    spec = contract()
    if args.check:
        print(encode(dict(plan=pin(spec['registration']), contract=pin(spec), **spec)).decode('ascii'))
        return
    require(args.contract == pin(spec) and sys.flags.isolated and sys.flags.dont_write_bytecode and
            sys.version.split()[0] == reset.PROFILE['python'] and sys.platform == 'win32', 'check acquisition contract')
    if args.measure:
        measure(args.measure.resolve(), spec)
    else:
        require(args.arm and args.phase, 'missing child key')
        child(args.child.resolve(), args.arm, args.phase, spec)


if __name__ == '__main__':
    main()
