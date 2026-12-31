"""One paired 32-arm acquisition: hold just the hand y sample for one or two packets.

No restart. Never invoke measurement to verify a card. See read_hold339.py instead.
"""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run339 as base
from run339 import (Actor, q, fb, reset, paths, save, read, pin, encode, require,
                    events, offsets, acquisition, oc, check_paths, roster, handover, TEST, digest)
import read_hold339 as audit
from read_hold339 import CLEAN, SCHEMA, HOLDS

ORIGINAL = '346b34ddb22b80c1d38275ac5fdcddf0909c22bdd40405bf35b63902566c979e'


def contract():
    require(pin(base.contract()) == ORIGINAL, 'clean code or enrollment changed')
    return dict(schema=SCHEMA, clean=CLEAN, original=ORIGINAL, jobs=audit.tickets(),
                code={p.name:digest(p) for p in (Path(__file__), Path(audit.__file__))})


class HoldView:
    """Resolve exactly one camera pair inside the packet clock, never during dispatch."""
    def __init__(self, raw, capture, tape, tick, count, text):
        self.raw = raw
        self.capture, self.tape, self.tick, self.count, self.text = capture, tape, tick, count, text
        self.data = None

    def __getitem__(self, key):
        require(key in oc.INPUTS, 'unavailable field')
        # The transport host reads instantaneous proprioception at every tick.
        # Only observe() asks for pixels; that starts the actor-facing snapshot.
        if self.data is None and key in oc.INPUTS[2:]:
            return self.raw[key]
        if self.data is None:
            require(self.tick == len(self.tape)*10 and self.tick < 280, 'duplicate or missing observation')
            fresh = self.capture()
            live = oc.observe(self.text, fresh)
            self.data = {k:fresh[k] for k in oc.INPUTS}
            source = self.tick
            if self.tick in HOLDS[self.count]:
                source = 140
                pos = self.data[oc.INPUTS[2]].copy()
                pos[1] = self.tape[14]['state'][1]
                self.data[oc.INPUTS[2]] = pos
            self.tape.append(dict(source=source, state=live.arrays()[2].tolist(),
                                  front=sha256(live.front).hexdigest(), wrist=sha256(live.wrist).hexdigest()))
        return self.data[key]


def reconstruct(private, positions, wire, text, count):
    """Rebuild all 28 delivered digests, changing only bytes 4:8 when masked.

    This checks the actor receipt against an independently transformed copy of
    the live vector. Only relative displacements and digests are exported.
    """
    require(len(private)==28 and len(positions)==280, 'incomplete sensor record')
    live, source = [], []
    for i,(sample,call) in enumerate(zip(private,wire['rows'],strict=True)):
        t = i*10
        expected = 140 if 150 <= t < 150+10*count else t
        require(call['tick'] == t and sample['source'] == expected, 'wrong held timing')
        state = np.asarray(sample['state'], dtype='<f4')
        require(state.shape==(9,) and np.isfinite(state).all(), 'bad state')
        if t:
            require(state[:3].tobytes() == np.asarray(positions[t-1],dtype='<f4').tobytes(), 'stale physical input')
        def fingerprint(payload):
            return pin([sha256(text.encode('utf8')).hexdigest(), sample['front'], sample['wrist'],
                        sha256(payload).hexdigest()])
        raw = state.tobytes()
        live.append(fingerprint(raw))
        if t != expected:
            held = np.asarray([positions[139][1]],dtype='<f4').tobytes()
            raw = raw[:4]+held+raw[8:]
        require(fingerprint(raw)==call['packet'], 'mismatched actor delivery')
        source.append(sample['source'])
    return dict(live=live, source_ticks=source, measured_dy=offsets(positions))


def control(work, job, env, renderer, initial, sim, trial, models, learner):
    words = {trial.scene.detail(k)['instruction']:k for k in ('ap','ar')}
    upper = Actor(models, words, learner)
    skill = Actor(models, words)
    rec = sim.TransferRecorder(env, trial.scene_id, trial.goal, oc.TICKS)
    target = sim.bank.inst(trial.scene.assignments(trial.goal)[0][0])
    states, positions, window, charges, private = [], [], [], [], []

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
        return HoldView(raw, capture, private, tick, job['count'], trial.prompt)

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
        tape, wire = oc.execute(work.parent.parent, job['registration'], job['arm'],
                                trial.prompt, view(initial), step, upper, skill, clock=perf_counter_ns)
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
    require(upper.motor.tick == skill.motor.tick == 280 and
            encode(upper.motor.deltas)==encode(skill.motor.deltas)==encode(audit.delivered(offsets(positions),job['count'])),
            'feedback not from measured hand position')
    sensor = reconstruct(private, positions, wire, trial.prompt, job['count'])
    save(work/'sensor_private.json', private)
    save(work/'sensor.json', sensor)
    save(work/'choice.json',dict(front=upper.front,distances=upper.distances,upper=upper.choice,skill=skill.choice))
    save(work/'dy.json',upper.motor.deltas)
    save(work/'events.json',events(rec))
    return fb.evidence(physical, states, positions, tape)


def child(root, source, training, spec, tag, phase):
    job, = [j for j in spec['jobs'] if j['id']==tag]
    unit = root/tag
    require(read(root/'reserved.json') == spec and read(unit/'issued.json') == job, 'not issued')
    directory = unit/phase
    if phase == 'replay':
        require((unit/'online/result.json').is_file() and (root/(job['key']+'.spent')).is_file(), 'missing arm')
    else:
        learner = q.learner(training)
        params, fit = roster.parameters(source)
        require(pin(fit) == q.prior.FIT, 'unregistered weights')
    directory.mkdir(exist_ok=False)
    save(directory/'entered.json', dict(key=job['key'], phase=phase))
    with handover(directory, tag[:2]) as (row, env, renderer, initial, _):
        require(encode(row) == encode(base.audit.baseline()['starts'][tag[:2]]), 'not the qualified pair')
        save(directory/'start.json', row)
        import vla_diag_atlas_session as sim
        trial = sim.Trial(TEST, int(tag[0]), 'a'+tag[1])
        require(pin(trial.prompt) == job['registration']['instruction'], 'prompt changed')
        if phase == 'online':
            result = control(directory, job, env, renderer, initial, sim, trial, params, learner)
        else:
            result = acquisition.replay(directory, env, sim, trial)
            online = unit/'online'
            proof = reconstruct(read(online/'sensor_private.json'), read(directory/'positions.json'),
                                read(online/'wire.json'), trial.prompt, job['count'])
            require(encode(proof)==encode(read(online/'sensor.json')) and
                    encode(audit.delivered(proof['measured_dy'],job['count']))==encode(read(online/'dy.json')),
                    'replay sensor mismatch')
            save(directory/'sensor.json', proof)
    save(directory/'result.json',result)


def collect(root,job):
    unit = root/job['id']
    row = base.collect(root,job)
    sensor = read(unit/'online/sensor.json')
    require(encode(sensor)==encode(read(unit/'replay/sensor.json')), 'replay delivery disagreement')
    record = dict(trial=row,sensor=sensor)
    audit.inspect(job,record)
    return record


def measure(root,source,training,spec):
    check_paths(root,spec)
    _,fit = roster.parameters(source)
    require(pin(fit) == q.prior.FIT, 'different fitted actor')
    root.mkdir(mode=0o700, exist_ok=False)
    save(root/'reserved.json',spec)
    doc = dict(schema=SCHEMA, clean=CLEAN, jobs=pin(spec['jobs']), trials=[])
    for job in spec['jobs']:
        tag = job['id']
        folder = root/tag
        folder.mkdir(exist_ok=False)
        save(folder/'issued.json',job)
        for phase in ('online','replay'):
            work = folder/phase
            with (folder/(phase+'.log')).open('xb') as log:
                subprocess.run([sys.executable,'-B','-I',str(Path(__file__).resolve()),'--child',str(root),
                                '--source',str(source),'--training',str(training),'--ticket',tag,
                                '--phase',phase,'--pin',pin(spec)],
                               env=paths.environment(work),stdout=log,stderr=subprocess.STDOUT,
                               check=True,timeout=360)
            print(tag,phase,'closed',flush=True)
        doc['trials'].append(collect(root,job))
    seal = pin(doc)
    report = audit.verify(doc,seal)
    with (root/'physical.json.gz').open('xb') as f:
        f.write(gzip.compress(encode(doc)+b'\n',mtime=0))
    save(root/'card.json',report)
    print('verified all',seal,flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',type=Path,help='future private path only, no simulation')
    mode.add_argument('--measure',type=Path,help='newly approved acquisition only')
    mode.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--source',type=Path,required=True,help='registered demonstration archive')
    cli.add_argument('--training',type=Path,required=True,help='registered training only')
    cli.add_argument('--ticket')
    cli.add_argument('--phase',choices=('online','replay'))
    cli.add_argument('--pin')
    args = cli.parse_args()
    spec = contract()
    source = args.source.resolve()
    training = args.training.resolve()
    if not args.child:
        audit.reference()
    if args.check:
        check_paths(args.check.resolve(),spec)
        _,fit = roster.parameters(source)
        require(pin(fit) == q.prior.FIT, 'changed fit')
        q.learner(training)
        print(pin(spec),len(spec['jobs']),pin(spec['jobs']))
        return
    require(args.pin==pin(spec) and sys.flags.isolated and sys.flags.dont_write_bytecode and
            sys.version.split()[0] == reset.PROFILE['python'] and sys.platform=='win32','unregistered command')
    if args.child:
        require(args.ticket and args.phase,'missing child identity')
        child(args.child.resolve(),source,training,spec,args.ticket,args.phase)
    else:
        q.learner(training)
        measure(args.measure.resolve(),source,training,spec)


if __name__ == '__main__':
    main()
