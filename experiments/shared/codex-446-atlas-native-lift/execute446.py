"""Organizer side: one live worker per shard, a fresh reset per physical key.

The caller supplies an admitted byte transport and a live resource/lease guard;
these are not part of an entrant's API. There is no retry path in this module.
"""
from concurrent.futures import ProcessPoolExecutor
import ctypes
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import sys
from time import monotonic, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import native446 as a
from native446 import run, need, digest, read, save, source, host, ROOT

sim = run.rt.rt.sim


def fresh(data, name, phase, store):
    need(store.resolve(strict=True) == store and store.is_dir() and not store.is_relative_to(ROOT), 'private ledger')
    for job in a.rows(data[1],name,phase):
        path = store/job['key']
        need(not path.is_symlink() and not path.exists(), 'reserved or attempted; never replay a key')


def check(data, model, phase, store):
    cat, plan = data
    h = plan['profiles'][model]['horizon']
    units = [run.inspect(store/j['key'],cat['starts'][j['index']],j,h) for j in a.rows(plan,model,phase)]
    doc = dict(plan=digest(plan), model=model, phase=phase, units=units)
    a.assess(data,model,phase,doc)
    return doc


def capacity(store, guard):
    until = monotonic()+180
    while True:
        guard()
        need(not (store/'STOP').exists() and shutil.disk_usage(store).free > 20*2**30 and monotonic() < until,
             'stop or capacity timeout')
        mem = (ctypes.c_uint64*8)()
        mem[0] = ctypes.sizeof(mem)
        need(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)), 'unknown capacity')
        if mem[2] > 8*2**30:
            run.rt.physical.resources(store)
            return
        sleep(3)


def relay(pipe, future, s, j, h, guard, exchange):
    """The simulator stages its own one-shot packet before handing it across the pipe."""
    deadline = monotonic()+340
    text = a.task.generate(j['index'],j['role'])[0]['instruction']
    for tick in [-1,*[i for i,_ in run.schedule(h)]]:
        while not pipe.poll(.2):
            if future.done():
                future.result()
                raise ValueError('premature completion')
            need(monotonic() < deadline, 'simulator timeout')
        buf = pipe.recv_bytes(400000)
        if tick == -1:
            need(buf == run.RESET, 'reset first')
            deadline = monotonic()+121
        else:
            run.validate_packet(buf,text,s['screen'] if not tick else None)
        guard()
        need(monotonic() < deadline, 'late packet')
        pipe.send_bytes(exchange(buf,min(55,deadline-monotonic())))


def issue(data, model, phase, store, batch, guard, exchange):
    fresh(data,model,phase,store)
    cat, plan = data
    h = plan['profiles'][model]['horizon']
    os.environ.update(sim.platform.environment(batch))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.profile()
    ctx = mp.get_context('spawn')
    opts = dict(max_workers=1,mp_context=ctx,initializer=sim.initialize,initargs=(batch,sim.locked()))
    need(host.host_pin() == plan['host'] and all(source(ROOT/k) == v for k,v in plan['sources'].items()),'source drift')
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as secondary:
        for j in a.rows(plan,model,phase):
            s = cat['starts'][j['index']]
            args = store/j['key'],s,j,h
            capacity(store,guard)
            folder = run.rt.rt.reserve(store,j['key'])
            save(folder/'issued.spent',j['key'])
            print('issued',model,s['id'],j['role'],flush=True)
            child, parent = ctx.Pipe()
            with parent, child:
                f = primary.submit(run.rt.invoke,plan['host'],run.measure,folder,s,j,h,child)
                relay(parent,f,s,j,h,guard,exchange)
                one, u = f.result(timeout=150)
            save(folder/'measured.json',u)
            token = run.token(u)
            capacity(store,guard)
            save(folder/'replay.spent',token)
            two, v = secondary.submit(run.rt.invoke,plan['host'],run.rt.replay,folder,s,j,run.STRIDE,token).result(timeout=240)
            need(one != two, 'shared replay process')
            save(folder/'verified.json',v)
            a.grade(s,j,h,run.inspect(folder,s,j,h))
            print('verified',model,s['id'],j['role'],round(u['stats']['wall_ns']/1e9,2),flush=True)
    guard()
    doc = check(data,model,phase,store)
    save(batch/'evidence.json',doc)
    return digest(doc)
