"""Fresh one-look proposals from two distinct workers, then one writer per tick."""
import argparse
import base64
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
import gc
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
from threading import Timer
from time import perf_counter_ns as now

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read374 as audit
from read374 import (GATE,HERE,LIMIT,N,PHASES,enc,f,key,lock,need,ordered,permit,pin,policy,read,save,sha,training)
import run373 as host


def receive(worker,data=b''):
    if data:
        need(worker.stdin.write(data)==len(data),'short write')
        worker.stdin.flush()
    line = worker.stdout.readline(20000)
    need(line.endswith(b'\n') and worker.poll() is None and len(line)<20000,'bad endpoint or partial reply')
    result = json.loads(line)
    need(line.rstrip(b'\r\n')==enc(result),'noncanonical reply')
    return result


def ask(worker,data,text,x,brain,bank):
    row = receive(worker,data)
    proposed = base64.b64decode(row.pop('plan'),validate=True)
    audit.endpoint(row,text,x,brain)
    _,section = policy.select(bank,x)
    h = row['head']
    need(row['packet']==sha(data) and proposed==section[h*f.SPAN:(h+1)*f.SPAN] and
         sha(proposed)==row['commands'],'proposal bytes or input changed')
    return row,proposed


def terminate(workers):
    for proc in workers:
        if proc.poll() is None:
            proc.kill()


@contextmanager
def endpoints(root,launch,directory,bank):
    procs = []
    try:
        procs.append(launch())
        procs.append(subprocess.Popen([sys.executable,'-B','-I',str(HERE/'policy374.py'),str(directory)],
                     stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=root,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
        watchdog = Timer(390,terminate,(procs,))
        watchdog.start()
        try:
            fit = training.inspect()
            need(receive(procs[0],bank)==dict(anchor=GATE,motor=fit['motor']) and
                 receive(procs[1])==dict(motor=fit['motor'],visual=fit['visual']),'unknown controller')
        finally:
            watchdog.cancel()
        yield procs
        for proc in procs:
            proc.stdin.close()
        for proc in procs:
            need(proc.wait(timeout=45)==0 and not proc.stdout.read(1),'unclean exit')
    finally:
        terminate(procs)


@contextmanager
def observe(m,raw):
    def z(packet):
        return round(float(packet['robot0_eef_pos'][2])*1e6)
    robot = m.env.env
    native = robot.step
    heights,chain,sent = [z(raw)],[],[]
    def instrument(u):
        before = u.tobytes()
        observation = native(u)
        need(before==u.tobytes(),'action was mutated')
        chain.append(m.state())
        sent.append(before)
        heights.append(z(observation[0]))
        return observation
    robot.step = instrument
    try:
        yield heights,chain,sent
        need(len(heights)==N+1 and len(chain)==len(sent)==N,'incomplete trace')
    finally:
        robot.step = native


def writer(side,margin,heights,owners,upper,lower,t0):
    import numpy as np
    active = side=='hybrid' and margin<2
    for tick in range(N):
        need(len(heights)==tick+1 and now()-t0<LIMIT,'stale feedback or overtime')
        active = active and not policy.prev.withdraw(heights)
        skill = side=='skill' or active
        owners.append('S' if skill else 'B')
        yield np.frombuffer(lower if skill else upper,dtype='<f4',count=7,offset=tick*28)
    # The host consumes exactly N actions. The ledger independently checks the return.


def acquire(renderer,m,text,raw,ref):
    state = m.state()
    renderer.update_scene(m.d,camera='agentview')
    pixels = renderer.render().copy()
    rgb = pixels.tobytes()
    need(pixels.shape==(256,256,3) and str(pixels.dtype)=='uint8' and sha(rgb)==ref['rgb']['agentview'] and
         state==m.state()==ref['start']['end'],'camera or reset mismatch')
    x = f.eef(raw)
    return x,policy.packet(text,rgb,x)


def store(path,data):
    with path.open('xb') as dst:
        dst.write(data)


def interact(folder,k,i,j,side,workers,bank):
    import mujoco as mj
    ref = audit.initial(i,j)
    with host.scene(folder,i,j,ref['start']) as (m,text,start,raw),mj.Renderer(m.m,height=256,width=256) as renderer:
        t0 = now()
        x,data = acquire(renderer,m,text,raw,ref)
        t1 = now()
        d,upper = ask(workers[0],data,text,x,True,bank)
        t2 = now()
        s,lower = ask(workers[1],data,text,x,False,bank)
        t3 = now()
        need(t3-t0<LIMIT,'late proposals')
        owners = []
        with observe(m,raw) as (z,chain,sent):
            commands = writer(side,d['margin'],z,owners,upper,lower,t0)
            motion,applied,_ = host.sim.execute(m,start,k,None,commands)
        end = now()
        need(end-t0<LIMIT and pin(chain)==motion['states'] and b''.join(sent)==applied.tobytes(),
             'control time, state or exact step mismatch')
    row = dict(key=k,front=ref['rgb']['agentview'],reads=1,x=x,brain=d,skill=s,owner=''.join(owners),
               clock=[end-t0,t1-t0,t2-t1,t3-t2,end-t3],z=z[:-1],motion=motion,chain=chain)
    for name,raw_bytes in [('packet',data),('upper',upper),('lower',lower),('step',applied.tobytes())]:
        store(folder/(name+'.bin'),raw_bytes)
    return row


def replay(folder,k,i,j):
    import numpy as np
    need(folder.name==k==read(folder/'issued.spent')==read(folder/'replay.spent'),'wrong replay key')
    saved = read(folder/'measured.json')
    data = (folder/'step.bin').read_bytes()
    need(sha(data)==saved['motion']['commands'],'changed command tape')
    tape = np.frombuffer(data,dtype='<f4').reshape(N,7)
    with host.scene(folder,i,j,audit.initial(i,j)['start'],True) as (m,_,start,raw):
        x = f.eef(raw)
        with observe(m,raw) as (z,chain,sent):
            motion,_,ns = host.sim.execute(m,start,k,None,iter(tape))
        need(enc(motion)==enc(saved['motion']) and x==saved['x'] and z[:-1]==saved['z'] and
             chain==saved['chain'] and b''.join(sent)==data,'independent physical replay divergence')
        return os.getpid(),pin([x,z[:-1],motion]),ns


def collected_replay(*args):
    try:
        return replay(*args)
    finally:
        gc.collect()


def originals(folder,row,i,j,side,bank):
    k = key(i,j,side)
    need(read(folder/'issued.spent')==read(folder/'replay.spent')==k==folder.name and
         enc(row)==enc(read(folder/'confirmed.json')) and enc(read(folder/'measured.json'))==
         enc({k:v for k,v in row.items() if k not in ('replay','replay_ns')}),'receipt drift')
    data,upper,lower,step = [(folder/(n+'.bin')).read_bytes() for n in ('packet','upper','lower','step')]
    job = audit.task.generate(i,j)[0]
    need(sha((folder/'task.bddl').read_bytes())==job['bddl'] and
         data==policy.packet(job['instruction'],data[-policy.prev.SIZE:],row['x']) and
         sha(data[-policy.prev.SIZE:])==row['front'] and sha(data)==row['brain']['packet']==row['skill']['packet'],
         'transported frame, x or text changed')
    _,selected = policy.select(bank,row['x'])
    for name,tape in (('brain',upper),('skill',lower)):
        h = row[name]['head']
        need(sha(tape)==row[name]['commands'] and selected[h*f.SPAN:(h+1)*f.SPAN]==tape,'changed proposal')
    expected = b''.join((lower if who=='S' else upper)[t*28:t*28+28] for t,who in enumerate(row['owner']))
    need(step==expected and sha(step)==row['motion']['commands'],'mismatched writer')


def trial(root,workers,verifier,q,bank):
    i,j,side = q
    k = key(*q)
    folder = root/k
    folder.mkdir()
    save(folder/'issued.spent',k)
    watchdog = Timer(175,terminate,(workers,))
    watchdog.start()
    try:
        row = interact(folder,k,i,j,side,workers,bank)
    finally:
        watchdog.cancel()
        gc.collect()
    save(folder/'measured.json',row)
    save(folder/'replay.spent',k)
    pid,digest,ns = verifier.submit(collected_replay,folder,k,i,j).result(timeout=240)
    need(pid!=os.getpid(),'not independent')
    row.update(replay=digest,replay_ns=ns)
    audit.verify_arm(row,i,j,side)
    save(folder/'confirmed.json',row)
    originals(folder,row,i,j,side,bank)
    return row


def setup(base,phase):
    order = permit(phase)
    need(base.is_dir() and not base.is_relative_to(training.ROOT) and
         not (HERE/(phase+'.json.gz')).exists() and order==read(HERE/'release.json'),'unknown authorization')
    directory,bank = training.inspect(base)
    need(audit.mixtures(bank)==audit.sealed(),'splice table drift')
    return base/('MOR-374-'+phase+'-'+order['plan'][:12]),order,directory,bank


def dispatch(base,phase,launch,admission):
    root,order,directory,bank = setup(base,phase)
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',order)
    host.initialize(root)
    records = []
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=host.initialize,
                             initargs=(root,)) as verifier, endpoints(root,launch,directory,bank) as workers:
        for q in ordered(PHASES[phase]):
            admission()
            need(not (root/'STOP').exists() and read(HERE/'release.json')==order and lock()==order['plan'],
                 'stopped or authority drift')
            row = trial(root,workers,verifier,q,bank)
            records.append(row)
            if len(records)%3==0:
                audit.triad(records[-3:],*q[:2])
            print('verified',len(records),*q,row['clock'][0]//1000000,'ms',flush=True)
    need(order==permit(phase),'final drift')
    summary,_ = audit.aggregate(records,PHASES[phase])
    doc = dict(phase=phase,plan=order['plan'],records=records,summary=summary)
    save(root/'complete.json',doc)
    print('closed',pin(doc),summary,flush=True)


def publish(base,phase):
    root,order,_,bank = setup(base,phase)
    need(read(root/'reserved.json')==order and {p.name for p in root.iterdir() if p.is_dir() and
         not p.name.startswith('worker-')}==set(order['keys']),'unexpected or missing attempts')
    doc = read(root/'complete.json')
    for row,q in zip(doc['records'],ordered(PHASES[phase]),strict=True):
        originals(root/key(*q),row,*q,bank)
    need(enc(audit.aggregate(doc['records'],PHASES[phase])[0])==enc(doc['summary']),'unsealed results')
    audit.packed(HERE/(phase+'.json.gz'),doc)
    print(pin(audit.verify(phase)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--publish',type=Path,required=True)
    cli.add_argument('phase',choices=PHASES)
    opt = cli.parse_args()
    publish(opt.publish.resolve(),opt.phase)
