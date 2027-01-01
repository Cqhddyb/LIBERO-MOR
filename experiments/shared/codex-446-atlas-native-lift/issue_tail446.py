"""Last never-issued keys of the original pilot only; no partial replay service."""
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from suffix446 import configure, sim, capacity, relay, host, ROOT
from evidence446 import a, run, fresh, remaining, check, inspect, need, digest, save, source


def issue(data,model,phase,store,batch,guard,exchange):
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
            inspect(folder,s,j,h)
            print('verified',model,s['id'],j['role'],round(u['stats']['wall_ns']/1e9,2),flush=True)
    guard()
    doc = check(data,model,phase,store)
    save(batch/'evidence.json',doc)
    return digest(doc)
