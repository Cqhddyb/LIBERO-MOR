"""Organizer-only orchestration. No model loader or standalone issuance entry point."""
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical456 as p
from physical456 import a, wire, need, sha, digest, canonical, read, save, source
import suffix446 as origin
import evidence446 as evidence

run = a.run
PLAN = '2046cf28040f7774ff473191d34c25252b831f7e44a604943c401da5eef296b9'
SERVICE = '3e591db4fae985481a42e30b04bc23995f09c704afd70eed29d302f4e46293b0'


def locked():
    s,plan = p.design()
    need(digest(plan)==PLAN and canonical(plan)==canonical(read(p.HERE/'plan.json')) and
         digest(['native-physical-episode-service',plan['actor'],[j['key'] for j in plan['jobs']]])==SERVICE and
         all(source(a.ROOT/k)==v for k,v in plan['inputs'].items()),'host, service or plan drift')
    return s,plan


def key_for(plan,job,t,text,payload):
    if t is None:
        need(payload==run.RESET,'bad reset')
        return digest(['reset',job['key']])
    typed,_ = wire.unpack(payload,text)
    return digest([plan['actor'],typed])  # Same actor + typed bytes as 455, never a route or directory name.


def reserve_model(root,prior,key,trace):
    need(root.resolve(strict=True)==root and prior.resolve(strict=True)==prior and prior!=root
         and a.valid(key) and not any(os.path.lexists(folder/k) for folder in (prior,root) for k in ('STOP',key)),
         'model input reserved, spent, or stopped')
    sub = root/key
    sub.mkdir()
    p.motor.c.write(sub/'spent',canonical(trace).encode('ascii'))
    return sub


def replay_alternating(folder,s,job,expected):
    """Independent no-image replay: consume the actual alternating-sink bytes, not applied.bin."""
    import numpy as np
    need(read(folder/'replay.spent')==expected and read(folder/'routes.json')['routes']['alternate']['applied']==
         expected['commands'],'no matching grant')
    tape = (folder/'alternate.bin').read_bytes()
    need(len(tape)==a.task.TICKS*28 and sha(tape)==expected['commands'],'alternate sink drift')
    with run.rt.scene(folder,s,job,True) as (monitor,start,_,_):
        cap = run.rt.Capture(monitor,run.STRIDE)
        then = perf_counter_ns()
        for row in np.frombuffer(tape,'<f4').reshape(a.task.TICKS,7):
            need(perf_counter_ns()-then<a.task.WALL_NS,'replay deadline')
            cap.step(row)
        ns = perf_counter_ns()-then
        motion = dict(start=digest(start),key=job['key'],signals=cap.signals,
                      sim_us=round((float(monitor.d.time)-monitor.time)*1e6),delivered=[b['applied'] for b in cap.blocks],
                      **cap.result())
    proof = digest([digest(motion),cap.blocks])
    need(ns<a.task.WALL_NS and b''.join(cap.actions)==tape and expected['attested']==proof,'different physics')
    return dict(replayed=digest(motion),replay_ns=ns,attested=proof)


def packets(root,prior,store,plan,job):
    folder = store/job['key']
    text = a.task.generate(job['index'],job['role'])[0]['instruction']
    keys = []
    for t in [None,*range(0,280,8)]:
        stem = 'reset' if t is None else f'q{t:03}'
        payload = (folder/(stem+'.spent')).read_bytes()
        key = key_for(plan,job,t,text,payload)
        sub = root/key
        need(not os.path.lexists(prior/key) and sub.resolve(strict=True)==sub and
             {f.name for f in sub.iterdir()}=={'spent','reply'} and
             read(sub/'spent')==dict(owner=job['key'],t=t,request=sha(payload)) and
             (sub/'reply').read_bytes()==(folder/(stem+'.reply')).read_bytes(),'private exchange drift')
        keys.append(key)
    need(len(set(keys))==36,'reused input')
    return keys


def collect(root,prior,store):
    s,plan = locked()
    units,records,keys = [],[],[]
    for j in plan['jobs']:
        f = store/j['key']
        need(f.resolve(strict=True)==f and (f/'alternate.bin').read_bytes()==(f/'applied.bin').read_bytes(),
             'wrong application')
        u = p.inspect(f,s,j,8)
        keys.extend(packets(root,prior,store,plan,j))
        entry = dict(model='oft',role=j['role'],witness=digest(u),transport=read(f/'routes.json'))
        p.check_one('oft',j,8,u,entry)
        units.append(u)
        records.append(entry)
    need(len(set(keys))==144 and {q.name for q in root.iterdir()}==set(keys),'unbound packet')
    return dict(plan=PLAN,service=SERVICE,units=units,transfers=records)


def issue(root,prior,store,batch,guard,exchange):
    s,plan = locked()
    p.fresh(store,plan)
    need(root==batch/'packets' and not os.path.lexists(root) and read(batch/'launch.spent')==
         dict(service=SERVICE,plan=PLAN),'missing authority')
    root.mkdir()
    origin.configure(batch)
    ctx = mp.get_context('spawn')
    opts = dict(max_workers=1,mp_context=ctx,initializer=origin.sim.initialize,initargs=(batch,origin.sim.locked()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as secondary:
        for j in plan['jobs']:
            origin.capacity(store,guard)
            folder = run.rt.rt.reserve(store,j['key'])
            save(folder/'issued.spent',j['key'])
            text = a.task.generate(s['index'],j['role'])[0]['instruction']
            pending = iter([None,*range(0,280,8)])

            def once(blob,limit):
                t = next(pending)
                key = key_for(plan,j,t,text,blob)
                sub = reserve_model(root,prior,key,dict(owner=j['key'],t=t,request=sha(blob)))
                guard()
                reply = exchange(blob,limit)
                p.motor.c.write(sub/'reply',reply)
                return reply

            print('issued physical role',j['role'],flush=True)
            child,parent = ctx.Pipe()
            with child,parent:
                future = primary.submit(run.rt.invoke,plan['host'],run.measure,folder,s,j,8,child)
                origin.relay(parent,future,s,j,8,guard,once)
                first,u = future.result(timeout=150)
            need(not list(pending),'skipped packets')
            save(folder/'measured.json',u)
            packets(root,prior,store,plan,j)
            guard()
            tx,tape = p.transfer(folder,s,'oft',j,8,u)
            save(folder/'routes.json',tx)
            p.motor.c.write(folder/'alternate.bin',tape)
            origin.capacity(store,guard)
            token = run.token(u)
            save(folder/'replay.spent',token)
            second,v = secondary.submit(run.rt.invoke,plan['host'],replay_alternating,folder,s,j,token).result(timeout=240)
            need(first!=second,'replay in original process')
            save(folder/'verified.json',v)
            p.inspect(folder,s,j,8)
            print('independent replay matched role',j['role'],'wall',round(u['stats']['wall_ns']/1e9,3),flush=True)
    guard()
    doc = collect(root,prior,store)
    save(batch/'evidence.json',doc)
    return doc
