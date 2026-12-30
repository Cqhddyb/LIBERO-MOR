"""One registered 2 x 4 engineering control. Reading results does not require this program."""
import argparse
from contextlib import contextmanager
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from time import get_clock_info, perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pair_j2_333 as audit
from pair_j2_333 import HERE, j2, oc, fb
from reset333 import capture, encode, pin, read, require, save, sources, state_digest
from run_feedback333 import SOURCES, digest


def contract():
    root = sources()
    clock = get_clock_info('perf_counter')
    require(clock.monotonic and not clock.adjustable and clock.resolution <= 1e-6, 'imprecise clock')
    pinned = dict(SOURCES)
    pinned['scripts/vla_diag_atlas_faults.py'] = 'bd8e862aa962ae0a9016549e18f18e5acf2f9ad71c7028aaebdb27013849fc5e'
    for name, stamp in pinned.items():
        require(digest(root/name) == stamp, 'changed source: '+name)
    require(digest(HERE/'reset_j2_333.py') == '4b9f794abb296d09289c77f2ef2c14bce16aebe089cfbdaddcd382c744dfd1bd',
            'unexpected qualification program')
    audit.baseline()
    files = ('reset333.py', 'reset_j2_333.py', 'feedback333.py', 'run_feedback333.py',
             'pair_j2_333.py', 'run_j2_333.py')
    return dict(schema=audit.SCHEMA, start=audit.BASE, trials=[audit.ticket(tag) for tag in audit.ORDER],
                code={name:digest(HERE/name) for name in files})


def paths(root):
    # Keep the full identity in the ledger; large, nested cache paths can fail on Windows.
    units = [root/(tag+suffix) for tag in audit.ORDER for suffix in ('-online', '-replay')]
    for unit in units:
        j2.environment(unit)
    return units


def trace(physics, states, xyz, joint, tape):
    a, b = (np.asarray(values, dtype='<f8') for values in (xyz, joint))
    require(a.shape == (280, 3) and b.shape == (280,) and np.isfinite(a).all() and np.isfinite(b).all(),
            'missing measured motion')
    require(len(states) == 280 and pin(states) == physics['states_sha256'] and states[-1] == physics['end']
            and tape.shape == (280, 7) and tape.dtype == np.float32 and
            sha256(tape.astype('<f4').tobytes()).hexdigest() == physics['commands_sha256'], 'corrupt trace')
    return dict(physical=physics, states=states, ee=sha256(a.tobytes()).hexdigest(),
                joint=sha256(b.tobytes()).hexdigest(), applied=pin(oc._fingerprints(tape)))


def online(work, request, env, renderer, initial, sim, trial):
    rec = sim.TransferRecorder(env, j2.SCENE, j2.GOAL, 280)
    target = sim.bank.inst(trial.scene.assignments(j2.GOAL)[0][0])
    fault = sim.faults.PhysicsFault(env.env, 'shoulder', target, start=11, strength=request['dose'])
    states, xyz, joint, charges, window = [], [], [], [], []

    def view(raw):
        tick = len(states)

        def pictures():
            require(tick == len(states) == len(charges)*10, 'stale, skipped or duplicate frame')
            before = state_digest(env)
            begin = perf_counter_ns()
            fresh, stats = capture(renderer, env, raw)
            charges.append(perf_counter_ns()-begin)
            require(before == state_digest(env) and all(s['std'] > 1 for s in stats.values()) and
                    len({s['rgb'] for s in stats.values()}) == 2, 'camera failure')
            return fresh
        return fb.DecisionView(raw, pictures)

    def step(action):
        with fault.tick(len(states)+1):
            raw, _, _, _ = env.env.step(action)
        sim.check_sim_healthy(env)
        states.append(state_digest(env))
        xyz.append(raw['robot0_eef_pos'].tolist())
        joint.append(float(rec.d.qpos[fault.pos]))
        if len(states) > 270:
            window.append(sim.atom_codes(env, rec, trial.scene))
        rec.tick(float(action[-1]))
        return view(raw)

    try:
        tape, wire = oc.execute(work.parent, request['registration'], request['arm'], trial.prompt,
                                view(initial), step, fb.Servo(True), fb.Servo(False), clock=perf_counter_ns)
    except oc.Interrupted as exc:
        save(work/'interrupted.json', exc.record)
        raise
    with (work/'commands.npy').open('xb') as out:
        np.save(out, tape, allow_pickle=False)
    proc = rec.finish()
    proc.pop('clock')  # Separate physical-tick sanity check; the host charges the actual control interval.
    positions = rec.poses[target]
    before = dict(touched=any(target in row for row in rec.robot_touch[:10]),
                  grasped=any(t <= 10 for t in proc['stable_grips'][target]),
                  lifted_30mm=bool(max(p[2]-positions[0][2] for p in positions[1:11]) >= .03))
    phys = dict(process=proc, endpoint=sim.terminal_readout(window, None), pretrigger=before,
                commands_sha256=sha256(tape.astype('<f4').tobytes()).hexdigest(), states_sha256=pin(states),
                end=states[-1], actuation=fault.stats())
    save(work/'wire.json', wire)
    save(work/'camera.json', charges)
    save(work/'motion.json', dict(xyz=xyz, joint=joint))
    return trace(phys, states, xyz, joint, tape)


@contextmanager
def observe_steps(native):
    """Observe the independent replay. Keep the real native object for the actuator hook."""
    require('step' not in vars(native), 'already instrumented')
    original = native.step
    idx = int(native.robots[0]._ref_joint_pos_indexes[1])
    xyz, joint = [], []

    def observe(*args, **kwargs):
        out = original(*args, **kwargs)
        xyz.append(out[0]['robot0_eef_pos'].tolist())
        joint.append(float(native.sim.data._data.qpos[idx]))
        return out

    native.step = observe
    try:
        yield xyz, joint
    finally:
        del native.step


def replay(work, request, env, sim, trial):
    source = work.parent/(request['tag']+'-online')
    tape = np.load(source/'commands.npy', allow_pickle=False)
    with observe_steps(env.env) as (xyz, joint):
        actions, physics, private, worker = sim.episode(env, trial, oc.TICKS, replay=tape,
                                                        physics_start=11, strength=request['dose'])
    require(worker is None and actions.tobytes() == tape.tobytes() and private['j2_rad'] == joint[:20],
            'wrong replay command or joint')
    motion = dict(xyz=xyz, joint=joint)
    receipt = trace(physics, private['states'], xyz, joint, actions)
    save(work/'motion.json', motion)
    require(encode(motion) == encode(read(source/'motion.json')) and
            encode(receipt) == encode(read(source/'result.json')), 'independent replay mismatch')
    return receipt


def child(root, spec, tag, phase):
    request = audit.ticket(tag)
    key = request['key']
    require(read(root/'reserved.json') == spec and read(root/(key+'.issued')) == request, 'missing issuance')
    work = root/(tag+'-'+phase)
    if phase == 'replay':
        require((root/(key+'.spent')).is_file() and (root/(tag+'-online')/'result.json').is_file(), 'unconfirmed')
    work.mkdir(exist_ok=False)
    save(work/'entered.json', dict(key=key, phase=phase))
    with j2.handover(work) as (row, env, renderer, initial):
        require(encode(row) == encode(audit.baseline()), 'different start')
        save(work/'start.json', row)
        import vla_diag_atlas_session as sim
        trial = sim.Trial(j2.SCENE, 0, j2.GOAL, 'shoulder')
        require(trial.prompt == j2.TEXT, 'changed instruction')
        if phase == 'online':
            result = online(work, request, env, renderer, initial, sim, trial)
        else:
            result = replay(work, request, env, sim, trial)
    save(work/'result.json', result)


def collect(root, tag):
    req = audit.ticket(tag)
    source, check = root/(tag+'-online'), root/(tag+'-replay')
    require(read(root/(req['key']+'.spent')) == dict(key=req['key'], plan=pin(req['registration']),
            arm=req['arm']) and all(encode(read(p/'start.json')) == encode(audit.baseline()) for p in (source, check)),
            'identity or handover')
    row = dict(tag=tag, start=audit.BASE, wire=read(source/'wire.json'), camera_ns=read(source/'camera.json'),
               online=read(source/'result.json'), replay=pin(read(check/'result.json')))
    audit.audit_trial(tag, row, audit.baseline()['packet'])
    return row


def measure(root, spec):
    paths(root)
    root.mkdir(mode=0o700, exist_ok=False)
    save(root/'reserved.json', spec)
    doc = dict(schema=audit.SCHEMA, trials=[], distances_nm={}, joint_rad={})
    for req in spec['trials']:
        tag = req['tag']
        save(root/(req['key']+'.issued'), req)
        for phase in ('online', 'replay'):
            unit = root/(tag+'-'+phase)
            with unit.with_suffix('.log').open('xb') as log:
                subprocess.run([sys.executable, '-B', '-I', str(HERE/'run_j2_333.py'), '--child', str(root),
                                '--tag', tag, '--phase', phase, '--contract', pin(spec)],
                               env=j2.environment(unit), stdout=log, stderr=subprocess.STDOUT,
                               timeout=360, check=True)
            print(tag, phase, 'closed', flush=True)
        doc['trials'].append(collect(root, tag))
    for a, b in audit.pairs():
        x, y = [read(root/(k+'-online')/'motion.json') for k in (a,b)]
        doc['distances_nm'][a+'_'+b] = fb.separation(x['xyz'], y['xyz'])
        if a[0] != b[0]:
            doc['joint_rad'][a[1]] = [abs(u-v) for u,v in zip(x['joint'][:20], y['joint'][:20], strict=True)]
    seal = pin(doc)
    card = audit.verify(doc, seal)
    with (root/'j2.json.gz').open('xb') as out:
        out.write(gzip.compress(encode(doc)+b'\n', mtime=0))
    save(root/'card.json', card)
    print('complete', seal)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', type=Path, help='check future path budget and code, no simulation')
    mode.add_argument('--measure', type=Path, help='only for a new authorized control')
    mode.add_argument('--child', type=Path, help=argparse.SUPPRESS)
    cli.add_argument('--contract')
    cli.add_argument('--tag', choices=audit.ORDER, help=argparse.SUPPRESS)
    cli.add_argument('--phase', choices=('online','replay'), help=argparse.SUPPRESS)
    args = cli.parse_args()
    spec = contract()
    if args.check:
        units = paths(args.check.resolve())
        print(encode(dict(contract=pin(spec), longest_cache=max(j2.cache_guard(p/'numba') for p in units),
                          keys=len({r['key'] for r in spec['trials']}))).decode('ascii'))
        return
    require(args.contract == pin(spec) and sys.flags.isolated and sys.flags.dont_write_bytecode and
            sys.version.split()[0] == j2.PROFILE['python'] and sys.platform == 'win32', 'acquisition contract')
    if args.measure:
        measure(args.measure.resolve(), spec)
    else:
        require(args.tag and args.phase, 'missing child tag')
        child(args.child.resolve(), spec, args.tag, args.phase)


if __name__ == '__main__':
    main()
