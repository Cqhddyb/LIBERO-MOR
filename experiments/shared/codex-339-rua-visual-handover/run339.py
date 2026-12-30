"""One authorized set of matched visual and language controllers. No restart or retry path."""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from time import get_clock_info, perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read339 as audit
import run338 as reference
from run338 import events, offsets, acquisition, fb, check_paths
from read339 import HERE, SCHEMA, q, oc, pin, encode, require, read
from train339 import TEST, ROOT, vision, reset, paths, save, digest, roster, handover


class Actor:
    """Both actors use the same 338 motor controller and feedback.

    Only the upper role predicts a swap, once, on the first live packet.
    The first forward pass and every digest are inside the call clock.
    """
    def __init__(self, models, words, learner=None):
        self.brain = learner
        self.words = words.copy()
        self.motor = reference.Controller(models, self.words.copy())
        self.front = self.distances = self.choice = self.instruction = None

    def __call__(self, packet):
        if self.motor.tick == 0:
            self.instruction = packet.text
            exchange = False
            if self.brain is not None:
                self.front = sha256(packet.front).hexdigest()
                self.distances = self.brain.distances(packet.front)
                exchange = self.distances[1] < self.distances[0]
            self.choice = vision.route(self.words[packet.text],exchange)
            self.motor.sentences = {packet.text:self.choice}
        require(packet.text == self.instruction, 'changed request')
        digest, delegate, block = self.motor(packet)
        if self.brain is not None:
            return digest, delegate, block
        return digest, block


def contract():
    clock = get_clock_info('perf_counter')
    require(clock.monotonic and not clock.adjustable and clock.resolution <= 1e-6, 'clock resolution')
    for name, value in acquisition.SOURCES.items():
        require(digest(ROOT/name)==value, 'dependency changed: '+name)
    modules = [acquisition,fb,reference,reference.audit,audit,sys.modules[__name__]]
    jobs = audit.tickets()
    return dict(schema=SCHEMA,jobs=jobs,qualified=q.plan(),starts=audit.START,
                code={Path(m.__file__).name:digest(Path(m.__file__)) for m in modules})


def control(work, job, env, renderer, initial, sim, trial, models, learner):
    words = {trial.scene.detail(k)['instruction']:k for k in ('ap','ar')}
    upper = Actor(models, words, learner)
    skill = Actor(models, words)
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
        return fb.DecisionView(raw, capture)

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
            encode(upper.motor.deltas)==encode(skill.motor.deltas)==encode(offsets(positions)),
            'feedback not from measured hand position')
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
        require(encode(row) == encode(audit.baseline()['starts'][tag[:2]]), 'not the qualified pair')
        save(directory/'start.json', row)
        import vla_diag_atlas_session as sim
        trial = sim.Trial(TEST, int(tag[0]), 'a'+tag[1])
        require(pin(trial.prompt) == job['registration']['instruction'], 'prompt changed')
        if phase == 'online':
            result = control(directory, job, env, renderer, initial, sim, trial, params, learner)
        else:
            result = acquisition.replay(directory, env, sim, trial)
            require(encode(offsets(read(directory/'positions.json'))) == encode(read(unit/'online/dy.json')),
                    'replay routing inputs differ')
    save(directory/'result.json',result)


def collect(root,job):
    tag = job['id']
    online,replay = root/tag/'online',root/tag/'replay'
    first = audit.baseline()['starts'][tag[:2]]
    require(all(encode(read(p/'start.json')) == encode(first) for p in (online,replay)) and
            read(root/(job['key']+'.spent')) == dict(key=job['key'],plan=pin(job['registration']),arm=job['arm']),
            'wrong ticket or start')
    row = dict(id=tag, start=pin(first), choice=read(online/'choice.json'),
               wire=read(online/'wire.json'), camera_ns=read(online/'charges.json'),
               events=read(online/'events.json'), dy=read(online/'dy.json'), online=read(online/'result.json'),
               replay=pin(read(replay/'result.json')))
    audit.inspect(job,row)
    return row


def measure(root,source,training,spec):
    check_paths(root,spec)
    _,fit = roster.parameters(source)
    require(pin(fit) == q.prior.FIT, 'different fitted actor')
    root.mkdir(mode=0o700, exist_ok=False)
    save(root/'reserved.json',spec)
    doc = dict(schema=SCHEMA, jobs=pin(spec['jobs']), trials=[])
    for job in spec['jobs']:
        tag = job['id']
        folder = root/tag
        folder.mkdir(exist_ok=False)
        save(folder/'issued.json',job)
        for phase in ('online','replay'):
            work = folder/phase
            with (folder/(phase+'.log')).open('xb') as log:
                subprocess.run([sys.executable,'-B','-I',str(HERE/'run339.py'),'--child',str(root),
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
