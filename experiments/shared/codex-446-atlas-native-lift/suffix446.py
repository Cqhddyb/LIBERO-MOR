"""Execute only the original pilot's never-issued keys, with the original control and replay."""
import multiprocessing as mp
import os
from pathlib import Path
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0,str(Path(__file__).resolve().parent))
from execute446 import capacity, relay, sim, host, ROOT
from pilot446 import a, run, need, fresh, check, remaining, digest, save, source


def configure(batch):
    # On Windows putenv(key, '') removes a key even when Python's mapping retains it.
    # Avoid rewriting unrelated, potentially empty Git/credential environment settings.
    changes = sim.platform.environment(batch)
    os.environ.update({k:v for k,v in changes.items() if os.environ.get(k) != v})
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.profile()


def issue(data, model, phase, store, batch, guard, exchange):
    fresh(data,model,phase,store)
    cat, plan = data
    h = plan['profiles'][model]['horizon']
    configure(batch)
    ctx = mp.get_context('spawn')
    opts = dict(max_workers=1,mp_context=ctx,initializer=sim.initialize,initargs=(batch,sim.locked()))
    need(host.host_pin() == plan['host'] and all(source(ROOT/k) == v for k,v in plan['sources'].items()),'source drift')
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as secondary:
        for j in remaining(plan,model):
            s = cat['starts'][j['index']]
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
