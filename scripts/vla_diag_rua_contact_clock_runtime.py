"""Trusted Windows CPU contact host. No resume or second delivery after an uncertain outcome."""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import ExitStack
import ctypes
from hashlib import sha256
import multiprocessing as mp
import os
from queue import SimpleQueue
import shutil
import sys
from threading import Event
from time import perf_counter_ns as clock

import vla_diag_rua_contact_clock as gate
from vla_diag_rua_contact_clock import contact, digest, canonical, need, read, save, sha, source, audit
import vla_diag_rua_host_jitter as timing
import vla_diag_rua_timed_receiver as sink


def files_ok(plan,upper,skill,asset):
    a = plan['native']['actor']
    need(source(upper)==a['upper'] and (source(skill) if skill else None)==a['skill'] and
         (asset is not None)==plan['check_asset'], 'changed participant')
    if asset is not None:
        h = sha256()
        with asset.open('rb') as f:
            for data in iter(lambda:f.read(1024*1024),b''):
                h.update(data)
        need(h.hexdigest()==a['config'], 'changed participant asset')


def preflight(store,plan,pin,files):
    files_ok(plan,*files)
    paths = [store/('batch-'+pin),*(store/j['key'] for j in plan['native']['jobs'])]
    need(store.is_absolute() and store.is_dir() and not store.is_relative_to(contact.host.ROOT) and
         not (store/'STOP').exists() and all(not f.exists() and not f.is_symlink() for f in paths),
         'invalid store, stopped, previously reserved, failed or interrupted; never retry')


def capacity(store,root,gb):
    ram = (ctypes.c_uint64*8)()
    ram[0] = ctypes.sizeof(ram)
    need(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ram)) and
         ram[2] > gb*2**30 and shutil.disk_usage(store).free>20*2**30 and
         not (store/'STOP').exists() and not (root/'STOP').exists(), 'stopped or insufficient resources')


def write(path,data):
    with path.open('xb') as out:
        out.write(data)


def block_hashes(tape,h):
    return [sha(tape[i:i+28*h]) for i in range(0,len(tape),28*h)]


def private(folder,start,job,actor,record):
    """Check the complete private inputs and continuous actuator payloads before authorizing replay."""
    trace,motion = record['trace'],record['motion']
    meta,_ = contact.task.generate(start['index'],job['role'])
    tape = (folder/'applied.bin').read_bytes()
    need(read(folder/'issued.spent')==folder.name==job['key']==motion['key'] and
         meta['request']==job['request'] and sha((folder/'task.bddl').read_bytes())==job['bddl'] and
         motion['commands']==sha(tape) and block_hashes(tape,actor['chunk'])==motion['delivered'],
         'incorrect physical originals')
    text = meta['instruction'].encode('utf8')
    header = len(text).to_bytes(4,'little')+text
    size = 256*256*3
    proposals = []
    for i,r in enumerate(trace['rows']):
        packet = (folder/f'packet-{i}.bin').read_bytes()
        images = packet[len(header):-36]
        need(packet.startswith(header) and len(images)==size*2 and sha(packet)==r['packet'] and
             sha(images[:size])==r['front'] and sha(images[size:])==r['wrist'] and sha(packet[-36:])==r['state'],
             'wrong instruction, state or image')
        proposals.append((folder/f'proposal-{i}.bin').read_bytes())
    audit(trace,actor['chunk'],actor['skill'] is not None,tape=tape,proposals=proposals)


def session(m,initial,text,views,advance,workers,h):
    """New contact protocol: only a frozen sensor package may be passed to the skill."""
    from vla_diag_rua_physical_clock import answer
    tasks,stop = SimpleQueue(),Event()
    received = dict(upper=[],skill=[])

    def bind(name):
        def ask(packet,cut):
            need(not stop.is_set(),'closed session')
            if name=='skill':
                need(received['upper'] and sha(packet)==received['upper'][-1], 'unmatched delegated packet')
            reply = workers[name](packet,cut)
            received[name].append(sha(packet))
            return reply
        return ask if name in workers else None

    with timing.resolution(), timing.Timer() as waiter, ThreadPoolExecutor(max_workers=1) as pool:
        thread = pool.submit(sink._loop,waiter,initial,text,advance,lambda f:views.freeze(m.d,f),tasks,stop,h)
        while (item:=tasks.get()) is not None:
            future,state,row,origin = item
            try:
                future.set_result(answer(views,text,state,row,bind('upper'),bind('skill'),h,origin))
            except BaseException as exc:
                future.set_exception(exc)
                break
        trace,tape,blocks,packets = thread.result()
    trace['screen'] = digest(views.screen)
    audit(trace,h,'skill' in workers,tape=tape,proposals=blocks)
    return trace,tape,blocks,packets,received


def measure(folder,start,job,plan,files):
    import vla_diag_contact_runtime as runtime
    import vla_diag_rua_physical_clock as live
    actor = plan['native']['actor']
    key = job['key']
    need(folder.name==read(folder/'issued.spent')==key,'unissued request')
    states,signals,raw = [],[],sha256()
    setup = clock()
    try:
        files_ok(plan,*files)
        with runtime.physical.scene(folder,start['index'],job['role'],start['screen']['start']) as scene, ExitStack() as stack:
            m,text,initial,obs = scene
            def step(cmd):
                now,_,_,_ = m.env.env.step(cmd.copy())
                states.append(m.state())
                need(abs((float(m.d.time)-m.time)*20-len(states))<1e-6, 'incorrect simulated time')
                signals.append(m.signals())
                d = m.d
                for x in (d.xpos[m.ids],d.xquat[m.ids],d.contact.geom[:d.ncon],d.contact.pos[:d.ncon],d.contact.dist[:d.ncon]):
                    raw.update(x.nbytes.to_bytes(8,'little'))
                    raw.update(x.tobytes())
                return now

            views = live.Views(stack,m.m,m.geom,initial,start['screen'])
            workers = {k:stack.enter_context(runtime.rt.peer(path,actor[k],actor['chunk']))
                       for k,path in zip(('upper','skill'),files[:2],strict=True) if path is not None}
            setup_ns = clock()-setup
            trace,tape,blocks,packets,received = session(m,obs,text,views,step,workers,actor['chunk'])
            sim_us = round((float(m.d.time)-m.time)*1e6)
    except BaseException as exc:
        failed = dict(key=key,states=digest(states),observed=len(states),signals=len(signals),error=sha(str(exc).encode()))
        if isinstance(exc,sink.Miss):
            failed['miss'] = exc.receipt
        save(folder/'invalid.json',failed)
        raise
    write(folder/'applied.bin',tape)
    for i,(packet,block) in enumerate(zip(packets,blocks,strict=True)):
        write(folder/f'packet-{i}.bin',packet)
        write(folder/f'proposal-{i}.bin',block)
    motion = dict(start=digest(initial),key=key,states=digest(states),raw=raw.hexdigest(),signals=signals,
                  sim_us=sim_us,commands=sha(tape),delivered=block_hashes(tape,actor['chunk']))
    return dict(key=key,setup_ns=setup_ns,trace=trace,motion=motion,received=received)


def dispatch(cat,start,plan,pin,store,files):
    import vla_diag_contact_runtime as runtime
    root = store/('batch-'+pin)
    def guard(initial=False):
        capacity(store,root,11 if initial else 8)
        gate.locked(cat,plan,pin)
        files_ok(plan,*files)
    preflight(store,plan,pin,files)
    guard(True)
    physical = runtime.physical
    os.environ.update(physical.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    physical.sim.profile()
    native = plan['native']
    actor = native['actor']
    runtime.rt.reserve(store,root.name)
    save(root/'plan.json',plan)
    folders = [runtime.rt.reserve(store,j['key']) for j in native['jobs']]
    options = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=physical.initialize,
                   initargs=(root,contact.ref.lock()))
    doc = dict(plan=pin,units=[])
    with ProcessPoolExecutor(**options) as sim, ProcessPoolExecutor(**options) as verifier:
        for folder,job in zip(folders,native['jobs'],strict=True):
            guard()
            save(folder/'issued.spent',job['key'])
            print('issued',start['id'],job['role'],flush=True)
            args = folder,start,job
            first,record = sim.submit(runtime.invoke,native['host'],measure,*args,plan,files).result(timeout=480)
            save(folder/'measured.json',record)
            private(*args,actor,record)
            token = dict(motion=digest(record['motion']),commands=record['motion']['commands'])
            guard()
            save(folder/'replay.spent',token)
            second,confirmed = verifier.submit(runtime.invoke,native['host'],runtime.replay,*args,
                                                actor['chunk'],token).result(timeout=200)
            need(first!=second, 'shared replay process')
            unit = dict(record,**confirmed)
            gate.check_one(start,actor,job,unit)
            save(folder/'verified.json',unit)
            doc['units'].append(unit)
            print('verified',start['id'],job['role'],flush=True)
    guard()
    seal = digest(doc)
    result = gate.verify(cat,plan,pin,doc,seal)
    save(root/'evidence.json',doc)
    save(root/'result.json',result)
    print('complete',seal,digest(result),flush=True)
