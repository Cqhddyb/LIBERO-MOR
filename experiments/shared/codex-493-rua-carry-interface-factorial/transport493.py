"""One-shot CPU organizer, distinct content registrations, no camera reads or decisions."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-492-rua-live-carry-tool')]
import plan492 as live
from plan492 import base, task, save, read, digest, canonical, valid, sha, source, need, ROOT
import vla_diag_rua_carry_interface as adapter
sys.path.insert(0,str(base.HERE))
import physical476 as worker
from physical476 import rt,control,put,identities,vacant

LIVE = 'c073c15fc998e0b3a9afafdb94f11933563213c4799553dfd5db629ba01122d5'
MODES = adapter.MODES[1:]


def transform(raw, mode, received=None):
    return adapter.convert(raw,mode,first=125,stop=195,width=10,received=received)


def design(store=None):
    groups, seen = live.previous()
    pending = read(live.HERE/'plan.json')
    need(digest(pending) == LIVE, 'changed in-flight reservations')
    seen.update(j['proof']['delivered'] for rows in pending['points'].values() for pt in rows for j in pt['branches'])
    need(len(seen) == 465, 'carry history drift')
    files = (Path(__file__),Path(adapter.__file__),Path(live.__file__))
    plan = dict(version='carry-interface-xy-v1', host=base.parent.host_pin(), history=digest(sorted(seen)),
                sources={**base.sources(),**{p.relative_to(ROOT).as_posix():source(p) for p in files}}, jobs=[])
    frozen = None if store else read(HERE/'plan.json')
    tapes = {}
    for index,g in groups.items():
        for role in range(4):
            meta = task.generate(index,role)[0]
            control_unit = g['units'][role]
            start = digest(g['screens'][0]['start'])
            need(start == control_unit['motion']['start'], 'control reset drift')
            stable = set()
            for mode in MODES:
                if store:
                    tape, proof = transform(base.skill(store,control_unit),mode)
                else:
                    proof = frozen['jobs'][len(plan['jobs'])]['proof']
                out = proof['delivered']
                need(proof['source'] == control_unit['motion']['commands'] and valid(out) and out not in seen and
                     valid(proof['unmodified']) and proof['mode'] == mode and proof['receipt_verified'] is False and
                     (proof['ticks'],proof['first'],proof['stop'],proof['width']) == (280,125,195,10) and
                     125 <= proof['first_change'] < 195 and 0 < proof['changed_rows'] <= 70 and
                     0 < proof['max_abs_error'] <= 2 and 0 <= proof['max_abs_block_sum_error'] < .04 and
                     (mode != 'mean' or proof['max_abs_block_sum_error'] < 1e-6), 'bad adapter proof or repeated path')
                key = digest([start,out])
                stable.add(proof['unmodified'])
                if store:
                    tapes[key] = tape
                plan['jobs'].append(dict(index=index,role=role,start=start,bddl=meta['bddl'],request=meta['request'],
                                         key=key,proof=proof))
                seen.add(out)
            need(len(stable) == 1, 'off-target edit')
    keys = base.keys(plan)
    need(len(set(keys)) == len(keys) == 145, 'reservation count')
    if not store:
        need(canonical(plan) == canonical(frozen), 'plan drift')
    return plan,groups,tapes


def check(job, u, groups):
    m = u['motion']
    control_unit = groups[job['index']]['units'][job['role']]['motion']
    need(set(u) == {'motion','wall_ns','replay_ns','replayed','receipt'} and
         u['receipt'] == dict(job['proof'],receipt_verified=True) and
         set(m) == {'start','key','states','raw','signals','commands','sim_us'} and
         m['key'] == job['key'] and m['start'] == job['start'] == control_unit['start'] and
         m['commands'] == job['proof']['delivered'] and all(valid(m[k]) for k in ('raw','states')) and
         len(m['signals']) == 280 and m['signals'][:125] == control_unit['signals'][:125] and
         m['sim_us'] == 14_000_000 and u['replayed'] == digest(m) and
         all(type(u[k]) is int and 0 < u[k] < task.WALL_NS for k in ('wall_ns','replay_ns')), 'invalid measurement')


def run_one(folder,job,screen,token):
    import numpy as np
    from run213 import engine
    k,reset,replay = identities(job['key'])
    need(folder.name == read(folder/'issued.spent') == read(folder.parent/reset/'owner') == k and
         read(folder/'job.json') == job, 'not reserved')
    meta,text = task.generate(job['index'],job['role'])
    path = folder/'input.bddl'
    if token is None:
        put(path,text.encode())
        raw = (folder/'sent.bin').read_bytes()
    else:
        need(read(folder/'replay.spent') == token and read(folder.parent/replay/'owner') == k, 'unauthorized replay')
        raw = (folder/'applied.bin').read_bytes()
    need(sha(raw) == job['proof']['delivered'] and sha(path.read_bytes()) == meta['bddl'] == job['bddl']
         and meta['request'] == job['request'], 'wrong tape or task')
    world = engine(path,meta['seed'])
    try:
        base.parent.ref.check_spec(meta,world.env.parsed_problem)
        need(not world.env.use_camera_obs and world.env.action_dim == 7, 'expected no cameras and OSC7')
        m,start,_ = control.monitor(world,meta)
        need(canonical(start) == canonical(screen['start']) and digest(start) == job['start'], 'reset drift')
        tape = np.frombuffer(raw,'<f4').reshape(280,7)
        motion,applied,elapsed = rt.sim.execute(m,start,k,'fixed',tape)
        need(applied.tobytes() == raw, 'transmission mismatch')
        if token is None:
            put(folder/'applied.bin',applied.tobytes())
            return dict(motion=motion,wall_ns=elapsed)
        need(token == digest(motion), 'different replay')
        return dict(replayed=token,replay_ns=elapsed)
    finally:
        world.close()


def confirm(groups,j,folder,transmitted):
    g = groups[j['index']]
    orig = base.skill(folder.parent,g['units'][j['role']])
    sent,proof = transform(orig,j['proof']['mode'],(folder/'applied.bin').read_bytes())
    need(sent == transmitted == (folder/'sent.bin').read_bytes() and proof == dict(j['proof'],receipt_verified=True),
         'broken end-to-end receipt')
    return proof


def collect(store,data):
    plan,groups,tapes = data
    records = []
    for j in plan['jobs']:
        k,reset,replay = identities(j['key'])
        d = store/k
        u = read(d/'measured.json')
        a,b = read(d/'pids.json')
        need(d.resolve(strict=True) == d and read(d/'job.json') == j and read(d/'issued.spent') == k and
             read(store/reset/'owner') == k == read(store/replay/'owner') and min(a,b)>0 and a != b and
             sha((d/'input.bddl').read_bytes()) == j['bddl'] and read(d/'replay.spent') == digest(u['motion']),
             'wrong reservation or shared worker')
        u = dict(u,**read(d/'verified.json'),receipt=confirm(groups,j,d,tapes[k]))
        check(j,u,groups)
        records.append(u)
    return dict(plan=digest(plan),units=records)


def issue(roots, data, grant, guard):
    plan, groups, tapes = data
    store = roots[0]
    need(grant['plan'] == digest(plan) and canonical(read(HERE/'plan.json')) == canonical(plan) and
         grant['worker'] == rt.sim.locked(), 'wrong permit')
    rt.sim.profile()
    guard()
    vacant(roots,base.keys(plan))
    root = rt.reserve(store,'batch-'+digest(plan))
    save(root/'launch.spent',grant)
    lane = control.Lane(store,root,plan)
    try:
        for n,j in enumerate(plan['jobs']):
            screen = groups[j['index']]['screens'][0]
            k,reset,replay = identities(j['key'])
            worker1 = lane.admit('primary')
            guard()
            vacant(roots,[k,reset,replay])
            folder = rt.reserve(store,k)
            save(folder/'issued.spent',k)
            save(folder/'job.json',j)
            put(folder/'sent.bin',tapes[k])
            save(rt.reserve(store,reset)/'owner',k)
            print('reserved',n+1,flush=True)
            a,u = worker1.submit(rt.once,plan['host'],run_one,folder,j,screen,None).result(timeout=235)
            save(folder/'measured.json',u)
            proof = confirm(groups,j,folder,tapes[k])
            worker2 = lane.admit('verifier')
            guard()
            vacant(roots,[replay])
            save(rt.reserve(store,replay)/'owner',k)
            token = digest(u['motion'])
            save(folder/'replay.spent',token)
            b,v = worker2.submit(rt.once,plan['host'],run_one,folder,j,screen,token).result(timeout=235)
            need(a != b, 'in-process replay')
            save(folder/'pids.json',[a,b])
            save(folder/'verified.json',v)
            check(j,dict(u,**v,receipt=proof),groups)
            print('verified',n+1,flush=True)
    finally:
        lane.close()
    result = digest(collect(store,data))
    save(root/'closed.json',dict(grant=digest(grant),seal=result))
    return result
