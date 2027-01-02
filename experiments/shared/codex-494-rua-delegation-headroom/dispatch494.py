"""Perturb only the delegated prefix; intervene on execution AFTER the adapter."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-493-rua-carry-interface-factorial')]
import transport493 as tx
from transport493 import (live, base, adapter, MODES, task, rt, control, put, identities, vacant,
                          canonical, digest, source, need, valid, read, save, sha, ROOT)

PREVIOUS = 'a836df81af3ef08cb88f014a7b9bbd155a447266f5c88ceb131eea42c341cd52'
REF = 'cbce4ab05baf16f81e822e9a70e6f60256d6dcc168b600f6f1901062efabdb25'


def transform(raw,mode,lost,patch,received=None):
    need(mode in MODES, 'native already measured')
    delegated,wire = adapter.convert(raw,mode,first=125,stop=145,width=10)
    reference, proof = base.card.intervene(raw,lost,patch)
    # Replace just the two blocks, then apply the outage to the delivered XY commands.
    sent = bytearray(reference)
    for t in range(125,145):
        off = 28*t
        if not 129 <= t < 129+lost:
            sent[off:off+8] = delegated[off:off+8]
    data = bytes(sent)
    need(all(data[t*28:t*28+8] == bytes(8) for t in range(129,129+lost)) and
         data[:125*28] == raw[:125*28] and data[145*28:] == reference[145*28:] and
         data[:146*28] != reference[:146*28] and
         all(data[t*28+8:t*28+28] == raw[t*28+8:t*28+28] for t in range(280)), 'leaking edit')
    if received is not None:
        need(type(received) is bytes and data == received,'wrong receiver')
    return data,dict(mode=mode,source=sha(raw),delivered=sha(data),prefix=sha(data[:146*28]),
                     nonplanar=proof['nonplanar'],reference=sha(reference),pre_fault=wire['delivered'],
                     suffix=sha(data[145*28:]),receipt_verified=received is not None)


def design(store=None):
    previous, groups, _ = tx.design()
    need(digest(previous)==PREVIOUS, '493 changed')
    refs = read(base.HERE/'plan.json')
    pending = read(live.HERE/'plan.json')
    need(digest(refs)==REF and digest(pending)==tx.LIVE,'changed support or pending tickets')
    if store:
        inputs = base.build(store)
        need(inputs[0]==refs and tx.worker.collect(store,inputs)==base.parent.ref.read(base.HERE/'physical.json.gz'),
             '476 private controls changed')
    seen = live.previous()[1]
    seen.update(j['proof']['delivered'] for v in pending['points'].values() for r in v for j in r['branches'])
    seen.update(j['proof']['delivered'] for j in previous['jobs'])
    need(len(seen)==513, 'content history')
    paths = [Path(__file__),Path(tx.__file__)]
    pins = {**previous['sources'], **{p.relative_to(ROOT).as_posix():source(p) for p in paths}}
    spec = dict(version='delegated-xy-before-outage-v1',host=previous['host'],sources=pins,
                reference=REF,history=digest(sorted(seen)),jobs=[])
    frozen = None if store else read(HERE/'plan.json')
    tapes,heads = {},set()
    for pos in range(0,64,2):
        for mode in MODES:
            for old in refs['jobs'][pos:pos+2]:
                if store:
                    raw = base.skill(store,groups[old['index']]['units'][old['role']])
                    sent,proof = transform(raw,mode,old['lost'],old['patch'])
                    need(sent[145*28:]==inputs[2][old['key']][145*28:], 'reference continuation differs')
                else:
                    proof = frozen['jobs'][len(spec['jobs'])]['proof']
                out = proof['delivered']
                action = old['proof']
                need(set(proof)=={'source','mode','delivered','prefix','nonplanar','reference','pre_fault','suffix','receipt_verified'}
                     and proof['mode']==mode and proof['receipt_verified'] is False and
                     all(valid(v) for k,v in proof.items() if k not in ('mode','receipt_verified')) and
                     out not in seen and proof['source']==action['source'] and proof['nonplanar']==action['nonplanar']
                     and proof['reference']==action['delivered'] and proof['prefix']!=action['prefix'],'repeated treatment')
                seen.add(out)
                key = digest([old['start'],out])
                spec['jobs'].append(dict(old,key=key,proof=proof))
                if store:
                    tapes[key] = sent
            a,b = [j['proof'] for j in spec['jobs'][-2:]]
            need(a['prefix']==b['prefix'] and a['prefix'] not in heads and a['pre_fault']==b['pre_fault'] and
                 a['suffix']!=b['suffix'],'non-unique or unmatched treatment')
            heads.add(a['prefix'])
    need(len(heads)==96 and len(set(base.keys(spec)))==577, 'wrong physical inventory')
    if not store:
        need(canonical(frozen)==canonical(spec),'record drift')
    return spec,groups,tapes


def primary(folder,j,screen):
    import numpy as np
    from run213 import engine
    k,reset,_ = identities(j['key'])
    need(folder.name == read(folder/'issued.spent') == read(folder.parent/reset/'owner') == k and
         read(folder/'job.json') == j,'not issued')
    meta,text = task.generate(j['index'],j['role'])
    path = folder/'input.bddl'
    put(path,text.encode())
    raw = (folder/'sent.bin').read_bytes()
    need(sha(raw)==j['proof']['delivered'] and sha(raw[:146*28])==j['proof']['prefix'] and
         sha(path.read_bytes())==meta['bddl']==j['bddl'] and meta['request']==j['request'],'wrong input')
    world = engine(path,meta['seed'])
    try:
        base.parent.ref.check_spec(meta,world.env.parsed_problem)
        need(not world.env.use_camera_obs and world.env.action_dim==7,'expected no cameras and OSC7')
        m,start,_ = control.monitor(world,meta)
        need(canonical(start)==canonical(screen['start']) and digest(start)==j['start'],'reset drift')
        prefix = []
        def source_rows():
            for t,u in enumerate(np.frombuffer(raw,'<f4').reshape(280,7)):
                if 0<t<=146:
                    prefix.append(m.state())
                yield u
        motion,applied,elapsed = rt.sim.execute(m,start,k,'fixed',source_rows())
        need(len(prefix)==146 and applied.tobytes()==raw,'wrong dispatch')
        put(folder/'applied.bin',applied.tobytes())
        return dict(motion=motion,wall_ns=elapsed,prefix_states=digest(prefix))
    finally:
        world.close()


def pair(a,b):
    need(a['prefix_states']==b['prefix_states'] and a['receipt']['prefix']==b['receipt']['prefix'] and
         a['motion']['signals'][:146]==b['motion']['signals'][:146] and
         a['motion']['commands']!=b['motion']['commands'],'different point or duplicate arm')


def check(job,u,groups):
    need(set(u)=={'motion','receipt','wall_ns','replayed','replay_ns','prefix_states'} and
         valid(u['prefix_states']) and u['receipt']==dict(job['proof'],receipt_verified=True),'bad receipt')
    # 493 also checks physical start, all 280 signals, common 125 observations and replay binding.
    projection = {k:v for k,v in u.items() if k!='prefix_states'}
    tx.check(job,projection,groups)


def confirm(store,groups,tapes,job):
    d = store/job['key']
    raw = base.skill(store,groups[job['index']]['units'][job['role']])
    sent,rec = transform(raw,job['proof']['mode'],job['lost'],job['patch'],(d/'applied.bin').read_bytes())
    need(sent==tapes[job['key']]==(d/'sent.bin').read_bytes() and rec==dict(job['proof'],receipt_verified=True),'wire drift')
    return rec


def collect(store,data):
    spec,groups,tapes = data
    units = []
    for n,j in enumerate(spec['jobs']):
        k,reset,replay = identities(j['key'])
        d = store/k
        a,b = read(d/'pids.json')
        u = read(d/'measured.json')
        need(d.resolve(strict=True)==d and read(d/'issued.spent')==read(store/reset/'owner')==read(store/replay/'owner')==k
             and read(d/'job.json')==j and sha((d/'input.bddl').read_bytes())==j['bddl'] and min(a,b)>0 and a!=b
             and read(d/'replay.spent')==digest(u['motion']),'unbound row or shared worker')
        u = dict(u,**read(d/'verified.json'),receipt=confirm(store,groups,tapes,j))
        check(j,u,groups)
        if n%2:
            pair(units[-1],u)
        units.append(u)
    return dict(plan=digest(spec),units=units)


def issue(roots,data,grant,guard):
    spec,groups,tapes = data
    store = roots[0]
    need(grant['plan']==digest(spec) and spec==read(HERE/'plan.json') and grant['worker']==rt.sim.locked(),'bad permit')
    rt.sim.profile()
    guard()
    vacant(roots,base.keys(spec))
    root = rt.reserve(store,'batch-'+digest(spec))
    save(root/'launch.spent',grant)
    lane = control.Lane(store,root,spec)
    try:
        for n,j in enumerate(spec['jobs']):
            screen = groups[j['index']]['screens'][0]
            k,reset,replay = identities(j['key'])
            first = lane.admit('primary')
            guard()
            vacant(roots,[k,reset,replay])
            d = rt.reserve(store,k)
            save(d/'issued.spent',k)
            save(d/'job.json',j)
            put(d/'sent.bin',tapes[k])
            save(rt.reserve(store,reset)/'owner',k)
            print('reserved',n+1,flush=True)
            pid,m = first.submit(rt.once,spec['host'],primary,d,j,screen).result(timeout=235)
            save(d/'measured.json',m)
            rec = confirm(store,groups,tapes,j)
            second = lane.admit('verifier')
            guard()
            vacant(roots,[replay])
            save(rt.reserve(store,replay)/'owner',k)
            token = digest(m['motion'])
            save(d/'replay.spent',token)
            other,v = second.submit(rt.once,spec['host'],tx.run_one,d,j,screen,token).result(timeout=235)
            need(pid!=other,'shared process')
            save(d/'pids.json',[pid,other])
            save(d/'verified.json',v)
            record = dict(m,**v,receipt=rec)
            check(j,record,groups)
            if n%2:
                pair(previous,record)
            previous = record
            print('receipt_verified',n+1,flush=True)
    finally:
        lane.close()
    seal = digest(collect(store,data))
    save(root/'closed.json',dict(grant=digest(grant),seal=seal))
    return seal
