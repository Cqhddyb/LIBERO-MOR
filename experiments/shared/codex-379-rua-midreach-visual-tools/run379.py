"""One live branch chosen by the worker; replay in a separate headless process."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
import gc
import gzip
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Timer
from time import perf_counter_ns as now

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read379 as audit
from read379 import (GATE, HERE, ROOT, TIMES, LIMIT, PHASES, controls, cue, enc, key, lock, need, ordered,
                     permit, pin, read, save, sha, task, wire)
import run378 as ref
from run378 import host, sim, store


def receive(worker,data=b''):
    if data:
        need(worker.stdin.write(data)==len(data),'short packet')
        worker.stdin.flush()
    line = worker.stdout.readline(20000)
    need(line.endswith(b'\n') and len(line)<20000 and worker.poll() is None,'short or failed reply')
    result = json.loads(line)
    need(line==enc(result)+b'\n','noncanonical reply')
    return result


def stop(worker):
    if worker.poll() is None:
        worker.kill()


@contextmanager
def endpoint(launch):
    worker = launch()
    timer = Timer(390,stop,(worker,))
    timer.start()
    try:
        need(receive(worker)==dict(anchor=GATE),'incorrect controller')
        timer.cancel()
        yield worker
        worker.stdin.close()
        need(worker.wait(timeout=45)==0 and not worker.stdout.read(1),'unclean controller exit')
    finally:
        timer.cancel()
        stop(worker)


def ask(folder, worker, field, prompt, frames, t0):
    need(now()-t0<LIMIT,'controller deadline expired')
    save(folder/(field+'.spent'),audit.call_key(folder.name,field))
    data = wire.packet(prompt,frames)
    start = now()
    reply = receive(worker,data)
    wait = now()-start
    save(folder/(field+'.json'),reply)
    need(now()-t0<LIMIT,'reply deadline expired')
    return audit.projection(reply,prompt,frames,field,wait)


@contextmanager
def writes(m):
    native = m.env.env.step
    sent = []
    def checked(u):
        raw = u.tobytes()
        result = native(u)
        need(raw==u.tobytes(),'mutated control')
        sent.append(raw)
        return result
    m.env.env.step = checked
    try:
        yield sent
    finally:
        m.env.env.step = native


def interact(folder,worker,q):
    import mujoco as mj
    i,j,event = q
    k = key(q)
    c = controls()[q]
    need(read(folder/'issued.spent')==k==folder.name,'wrong issuance')
    with ref.scene(folder,i,j,c['start']) as (m,start),mj.Renderer(m.m,height=256,width=256) as camera:
        t0 = now()
        frames,reads,trace,chain,turns = [],[],{},[],{}
        def observe(t):
            need(TIMES[len(frames)]==t,'out-of-order camera call')
            rgb,ns = ref.capture(m,camera)
            if t!=task.scene.TICKS:
                need(sha(rgb)==c['keep']['images'][len(frames)],'unmatched pre-action frame')
            frames.append(rgb)
            reads.append(ns)

        def live():
            # Both tools start from the same pre-event geometry. The tool implementation
            # observes robot feedback; neither candidate gets the external event label.
            dy = task.shift(i,task.EVENTS[j+1])[j]
            paths = {'keep':ref.path(m,j,0),'redirect':ref.path(m,j,dy)}
            for t in range(task.scene.TICKS):
                if t==task.BEFORE:
                    observe(t)
                    trace.update(ref.intervene(m,i,event))
                if t==task.RETURN:
                    observe(t)
                    trace['resume'] = m.state()
                    expected = c['keep']['trace']
                    need(all(v==expected[name] for name,v in trace.items()),'changed approach before dispatch')
                    turns['tool'] = ask(folder,worker,'tool',cue(q),frames,t0)
                    tool = turns['tool']['value'] or 'keep'
                if t < task.RETURN:
                    u = next(paths['keep'])
                    need(next(paths['redirect']).tobytes()==u.tobytes(),'different pre-grant approaches')
                else:
                    u = next(paths[tool])
                    if t==task.RETURN:
                        trace['command17'] = sha(u.tobytes())
                need(now()-t0<LIMIT,'write after deadline')
                yield u
                if t < task.RETURN:
                    chain.append([sha(u.tobytes()),m.state()])
                    if t+1 in (task.BEFORE,task.RETURN):
                        trace['first'+str(t+1)] = pin(chain)

        with writes(m) as sent:
            motion,actions,_ = sim.execute(m,start,k,None,live())
        observe(task.scene.TICKS)
        applied = turns['tool']['value'] or 'keep'
        turns['aligned'] = ask(folder,worker,'aligned',cue(q,applied),frames,t0)
        wall = now()-t0
        need(wall<LIMIT and len(sent)==task.scene.TICKS and b''.join(sent)==actions.tobytes(),
             'missing, late or altered write')
    for tick,frame in zip(TIMES,frames,strict=True):
        store(folder/f'f{tick}.rgb',frame)
    store(folder/'applied.bin',actions.tobytes())
    return dict(key=k,images=list(map(sha,frames)),ticks=TIMES,read_ns=reads,**turns,motion=motion,trace=trace,
                written=sha(b''.join(sent)),wall_ns=wall,rest_ns=wall-sum(reads)-sum(t['wait_ns'] for t in turns.values()))


def replay(folder,q):
    import numpy as np
    i,j,event = q
    k = key(q)
    need(read(folder/'issued.spent')==read(folder/'replay.spent')==k==folder.name,'wrong replay ticket')
    row = read(folder/'measured.json')
    data = (folder/'applied.bin').read_bytes()
    need(sha(data)==row['motion']['commands']==row['written'],'changed execution')
    tape = np.frombuffer(data,dtype='<f4').reshape(task.scene.TICKS,7)
    arm = dict(key=k,role=j,event=event,tool=row['tool']['value'] or 'keep')
    with ref.scene(folder,i,j,read(folder/'reset.json'),True) as (m,start):
        motion,tr,_,_,_,elapsed = ref.execute(m,start,i,arm,None,tape)
    need(enc([motion,tr])==enc([row['motion'],row['trace']]),'physical replay drift')
    gc.collect()
    return os.getpid(),pin([motion,tr]),elapsed


def originals(folder,row,q):
    k = key(q)
    need(read(folder/'issued.spent')==read(folder/'replay.spent')==k==folder.name and
         read(folder/'reset.json')==controls()[q]['start'] and enc(row)==enc(read(folder/'confirmed.json')) and
         enc(read(folder/'measured.json'))==enc({n:v for n,v in row.items() if n not in ('replayed','replay_ns')}) and
         sha((folder/'task.bddl').read_bytes())==task.generate(*q[:2])[0]['bddl'] and
         sha((folder/'applied.bin').read_bytes())==row['written'],'private receipt or executed bytes drift')
    frames = [(folder/f'f{t}.rgb').read_bytes() for t in TIMES]
    need(list(map(sha,frames))==row['images'],'camera content drift')
    tool = row['tool']['value'] or 'keep'
    for field,prompt,images in [('tool',cue(q),frames[:2]),('aligned',cue(q,tool),frames)]:
        raw = read(folder/(field+'.json'))
        need(read(folder/(field+'.spent'))==audit.call_key(k,field) and
             enc(audit.projection(raw,prompt,images,field,row[field]['wait_ns']))==enc(row[field]),
             'request, response or generated command changed')


def trial(root,worker,verifier,q):
    k = key(q)
    folder = root/k
    folder.mkdir()
    save(folder/'issued.spent',k)
    save(folder/'reset.json',controls()[q]['start'])
    timer = Timer(180,stop,(worker,))
    timer.start()
    try:
        row = interact(folder,worker,q)
    finally:
        timer.cancel()
        gc.collect()
    save(folder/'measured.json',row)
    save(folder/'replay.spent',k)
    pid,digest,ns = verifier.submit(replay,folder,q).result(timeout=240)
    need(pid!=os.getpid(),'not an independent process')
    row.update(replayed=digest,replay_ns=ns)
    audit.check(row,q)
    save(folder/'confirmed.json',row)
    originals(folder,row,q)
    return row


def setup(base,phase):
    order = permit(phase)
    need(base.is_dir() and not base.is_relative_to(ROOT) and not (HERE/(phase+'.json.gz')).exists() and
         not (HERE/'tail.json.gz').exists() and order==read(HERE/'release.json'),'closed or unauthorized')
    return base/('MOR-379-'+phase+'-'+order['plan'][:12]),order


def dispatch(base,phase,launch,admission):
    root,order = setup(base,phase)
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',order)
    host.initialize(root)
    records = []
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=host.initialize,
                             initargs=(root,)) as verifier, endpoint(launch) as worker:
        for q in ordered(phase):
            admission()
            need(not (root/'STOP').exists() and read(HERE/'release.json')==order and lock()==order['plan'],
                 'authority drift')
            row = trial(root,worker,verifier,q)
            records.append(row)
            print('verified',len(records),*q,row['wall_ns']//1000000,'ms',flush=True)
    need(order==permit(phase),'final drift')
    stats,_ = audit.summarize(records,ordered(phase))
    doc = dict(phase=phase,plan=order['plan'],records=records,summary=stats)
    save(root/'complete.json',doc)
    print('closed',pin(doc),flush=True)


def publish(base,phase):
    root,order = setup(base,phase)
    need(read(root/'reserved.json')==order and {p.name for p in root.iterdir() if p.is_dir() and
         not p.name.startswith('worker-')}==set(order['keys']),'unexpected or missing attempts')
    doc = read(root/'complete.json')
    for row,q in zip(doc['records'],ordered(phase),strict=True):
        originals(root/key(q),row,q)
    need(enc(audit.summarize(doc['records'],ordered(phase))[0])==enc(doc['summary']),'unsealed results')
    store(HERE/(phase+'.json.gz'),gzip.compress(enc(doc)+b'\n',mtime=0))
    print(pin(audit.verify(phase)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--publish',type=Path,required=True)
    cli.add_argument('phase',choices=PHASES)
    opt = cli.parse_args()
    publish(opt.publish.resolve(),opt.phase)
