"""Single-issue organizer runner. No restart, partial score, retry, or automatic new key."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack, contextmanager
import ctypes
from hashlib import sha256
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter_ns as clock

sys.path.insert(0,str(Path(__file__).resolve().parent))
import paired431 as p
from paired431 import HERE, h, base, need, read, save, digest, canonical, source, sha


def resources(store):
    mem = (ctypes.c_uint64*8)()
    mem[0] = ctypes.sizeof(mem)
    need(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and
         mem[2]>8*2**30 and shutil.disk_usage(store).free>20*2**30 and not (store/'STOP').exists(),
         'stopped or insufficient host capacity')


@contextmanager
def timer():
    library = ctypes.windll.winmm
    need(library.timeBeginPeriod(1)==0,'timer unavailable')
    try:
        yield
    finally:
        need(library.timeEndPeriod(1)==0,'timer not returned')


def put(path, data):
    with path.open('xb') as f:
        f.write(data)


def private(folder,s,spec,measured):
    j,arm = spec['job'],spec['arm']
    t,m = measured['trace'],measured['motion']
    tape = (folder/'applied.bin').read_bytes()
    need(read(folder/'issued.spent')==j['key']==folder.name and sha((folder/'input.bddl').read_bytes())==j['bddl']
         and sha(tape)==m['commands'] and base.block_hashes(tape)==m['delivered'], 'wrong physical tape')
    rows = t['rows']
    proposals = [(folder/f'proposal-{i}.bin').read_bytes() for i in range(len(rows))]
    packets = [(folder/f'packet-{i}.bin').read_bytes() for i in range(len(rows))]
    p.audit(t,20,p.ARMS[arm][1] is not None,tape=tape,proposals=proposals)
    meta = h.pairs.reference.generate(s['index'],j['side'])[0]
    dx = p.feedback(rows,packets,meta['instruction'])
    need(dx==measured['dx_um'] and meta['request']==j['request'], 'wrong displacement or feedback input')
    p.validate_path(arm,rows,measured['head'],dx)


def measure(folder,s,spec,actor,plan):
    import vla_diag_pair_runtime as rt
    import vla_diag_rua_physical_clock as live
    j,arm = spec['job'],spec['arm']
    need(read(folder/'issued.spent')==j['key']==folder.name, 'unissued request')
    p.actor_check(actor,plan)
    states,signals,raw = [],[],sha256()
    setup = clock()
    try:
        with rt.scene(folder,s,j,False) as (monitor,initial,start), ExitStack() as stack:
            def advance(cmd):
                obs,_,_,_ = monitor.env.env.step(cmd)
                states.append(monitor.state())
                need(abs((float(monitor.d.time)-monitor.time)*20-len(states))<1e-6,'skipped physical tick')
                signals.append(monitor.signals())
                d = monitor.d
                for a in (d.xpos[monitor.ids],d.xquat[monitor.ids],d.contact.geom[:d.ncon],
                          d.contact.pos[:d.ncon],d.contact.dist[:d.ncon]):
                    raw.update(a.nbytes.to_bytes(8,'little'))
                    raw.update(a.tobytes())
                return obs
            views = live.Views(stack,monitor.m,monitor.geom,start,s['screen'])
            peers = [stack.enter_context(rt.peer(actor/k,plan['actor'][k],20)) if k else None for k in p.ARMS[arm]]
            text = monitor.j['instruction']
            with timer():
                startup = clock()-setup
                trace,tape,proposals,packets = live.run(views,monitor.d,initial,text,advance,*peers)
            sim_us = round((float(monitor.d.time)-monitor.time)*1e6)
    except BaseException as exc:
        save(folder/'invalid.json',dict(key=j['key'],state_count=len(states),signal_count=len(signals),
                                        states=digest(states),type=type(exc).__name__,error=sha(str(exc).encode())))
        raise
    put(folder/'applied.bin',tape)
    for i,(packet,block) in enumerate(zip(packets,proposals,strict=True)):
        put(folder/f'packet-{i}.bin',packet)
        put(folder/f'proposal-{i}.bin',block)
    heads = read(base.HERE/'design.json')['config']['heads']
    head, = [k for k,v in heads.items() if v['clean_keep']['blocks'][0]==trace['rows'][0]['selected']]
    dx = p.feedback(trace['rows'],packets,text)
    motion = dict(start=digest(start),key=j['key'],states=digest(states),raw=raw.hexdigest(),signals=signals,
                  commands=sha(tape),sim_us=sim_us,delivered=base.block_hashes(tape))
    return dict(key=j['key'],arm=arm,trace=trace,motion=motion,head=head,dx_um=dx,start_ns=startup)


def frozen(plan,actor):
    need(plan['host']==h.host_pin() and all(source((HERE/name) if (HERE/name).is_file() else
         (base.HERE/name) if name=='contact406.py' else (h.SCRIPTS/name))==pin for name,pin in plan['src'].items()),
         'host or reader drift')
    p.actor_check(actor,plan)


def run(cat,plan,phase,ticket,store,actor):
    import vla_diag_pair_runtime as rt
    group = plan['batches'][phase]
    root = store/('clock-'+digest(ticket))
    resources(store)
    need(store.is_dir() and not store.is_relative_to(h.ROOT) and not root.exists() and
         not (HERE/(phase+'.json.gz')).exists() and not (HERE/(phase+'.seal.json')).exists() and
         all(not (store/r['job']['key']).exists() for r in group), 'spent; no re-entry')
    frozen(plan,actor)
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    s, = h.pairs.select(cat,[p.PHASES[phase]])
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                initargs=(root,rt.sim.locked()))
    rt.reserve(store,root.name)
    save(root/'issued.spent',ticket)
    doc = dict(ticket=digest(ticket),units=[])
    with ProcessPoolExecutor(**opts) as sim, ProcessPoolExecutor(**opts) as verifier:
        for spec in group:
            j = spec['job']
            resources(store)
            frozen(plan,actor)
            folder = rt.reserve(store,j['key'])
            save(folder/'issued.spent',j['key'])
            print('issued',j['pair'],j['side'],spec['arm'],flush=True)
            one,measured = sim.submit(rt.once,plan['host'],measure,folder,s,spec,actor,plan).result()
            save(folder/'measured.json',measured)
            private(folder,s,spec,measured)
            token = dict(motion=digest(measured['motion']),commands=measured['motion']['commands'])
            resources(store)
            save(folder/'replay.spent',token)
            two,verified = verifier.submit(rt.once,plan['host'],rt.replay,folder,s,j,token,20).result()
            need(one!=two,'same process')
            unit = dict(measured,**verified)
            p.grade(s,spec,unit)
            save(folder/'verified.json',unit)
            doc['units'].append(unit)
            print('verified',j['pair'],j['side'],spec['arm'],flush=True)
    frozen(plan,actor)
    report = p.assess(cat,plan,phase,doc)
    save(root/'evidence.json',doc)
    save(root/'result.json',report)
    print('closed',len(doc['units']),digest(doc))


def publish(cat,plan,phase,ticket,store,actor):
    frozen(plan,actor)
    root = store/('clock-'+digest(ticket))
    need(read(root/'issued.spent')==ticket,'wrong release')
    doc = read(root/'evidence.json')
    report = p.assess(cat,plan,phase,doc)
    need(canonical(report)==canonical(read(root/'result.json')),'changed result')
    s, = h.pairs.select(cat,[p.PHASES[phase]])
    for spec,unit in zip(plan['batches'][phase],doc['units'],strict=True):
        folder = store/spec['job']['key']
        measured = read(folder/'measured.json')
        need(measured=={k:v for k,v in unit.items() if k not in ('replayed','replay_ns')} and
             read(folder/'verified.json')==unit and read(folder/'replay.spent')==dict(motion=unit['replayed'],
             commands=unit['motion']['commands']), 'wrong private evidence')
        private(folder,s,spec,measured)
    put(HERE/(phase+'.json.gz'),gzip.compress((canonical(doc)+'\n').encode('ascii'),mtime=0))
    save(HERE/(phase+'.seal.json'),dict(evidence=digest(doc),report=digest(report)))
    print('report',digest(p.check(cat,plan,phase)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--actor',type=Path,required=True)
    cli.add_argument('--store',type=Path,required=True)
    cli.add_argument('--pin',required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    for opt in ('preflight','issue','publish'):
        mode.add_argument('--'+opt,choices=p.PHASES)
    args = cli.parse_args()
    cat = h.catalog(args.archive)
    plan = p.locked(cat)
    phase = args.preflight or args.issue or args.publish
    if phase=='rest':
        p.check(cat,plan,'pilot')
    ticket = p.authorize(plan,phase)
    need(args.pin==digest(ticket),'wrong independent release pin')
    actor,store = args.actor.resolve(strict=True),args.store.resolve(strict=True)
    if args.preflight:
        frozen(plan,actor)
        need(not store.is_relative_to(h.ROOT) and not (store/'STOP').exists() and
             not (store/('clock-'+args.pin)).exists() and all(not (store/r['job']['key']).exists()
             for r in plan['batches'][phase]),'already issued or stopped')
        print('unissued',len(plan['batches'][phase]),digest(ticket))
    elif args.issue:
        run(cat,plan,phase,ticket,store,actor)
    else:
        publish(cat,plan,phase,ticket,store,actor)
