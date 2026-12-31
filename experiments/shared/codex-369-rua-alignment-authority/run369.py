"""Paired physical host. A site launcher supplies an admitted, offline upper process."""
import base64
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
from threading import Timer
from time import perf_counter_ns as now

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read369 as audit
from read369 import (GATE,HERE,LIMIT,N,PHASES,enc,fit,fit_data,key,lock,need,ordered,pin,policy,read,
                     save,sha,source)
import fit369 as local


def wire(proc,data):
    need(proc.stdin.write(data)==len(data),'short write')
    proc.stdin.flush()
    return receive(proc)


def receive(proc):
    raw = proc.stdout.readline(20000)
    need(raw.endswith(b'\n') and proc.poll() is None,'lost worker or partial reply')
    row = json.loads(raw)
    need(raw.rstrip(b'\r\n')==enc(row),'unexpected encoding or duplicate field')
    return row


def ask(proc,data,text,brain):
    response = wire(proc,data)
    plan = base64.b64decode(response.pop('plan'),validate=True)
    audit.receipt(response,text,brain)
    need(len(plan)==policy.SPAN and sha(plan)==response['commands'] and response['packet']==sha(data),
         'wire changed action or observation')
    return response,plan


@contextmanager
def endpoints(root,launch,directory,bank):
    procs = []
    try:
        brain = launch()
        procs.append(brain)
        skill = subprocess.Popen([sys.executable,'-I','-B',str(HERE/'policy369.py'),str(directory)],
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=root,
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        procs.append(skill)
        watchdog = Timer(390,terminate,(procs,))
        watchdog.start()
        try:
            need(wire(brain,bank)==dict(anchor=GATE,motor=fit()['motor']) and
                 receive(skill)==dict(motor=fit()['motor'],centroids=fit()['centroids']),'unqualified controller')
        finally:
            watchdog.cancel()
        yield brain,skill
        for proc in procs:
            proc.stdin.close()
        for proc in procs:
            need(proc.wait(timeout=45)==0 and not proc.stdout.read(1),'unclean worker exit')
    finally:
        terminate(procs)


def terminate(procs):
    for p in procs:
        if p.poll() is None:
            p.kill()


def decision(brain,side,active,z):
    if len(z)==1:
        active = side=='hybrid' and brain['margin']<2
    return active and not policy.withdraw(z)


def interact(procs,m,text,initial,raw,i,side,k,r):
    import numpy as np
    z,owners,rows,actions,states = [],[],[],[],[]
    active,rawhash = False,sha256()
    t0 = now()
    rgb = local.capture(r,m,i)
    data = policy.packet(text,rgb)
    a = now()
    brain,upper = ask(procs[0],data,text,True)
    b = now()
    skill,lower = ask(procs[1],data,text,False)
    c = now()
    need(c-t0<LIMIT,'late proposals')
    for t in range(N):
        z.append(round(float(raw['robot0_eef_pos'][2])*1e6))
        active = decision(brain,side,active,z)
        chosen = (lower if active else upper)[t*28:t*28+28]
        owners.append('S' if active else 'B')
        u = np.frombuffer(chosen,dtype='<f4').copy()
        need(u.shape==(7,) and np.max(abs(u))<=1 and now()-t0<LIMIT,'invalid or late action')
        raw,_,_,_ = m.env.env.step(u)
        need(abs((float(m.d.time)-m.time)*20-t-1)<1e-6 and u.tobytes()==chosen,'step or action changed')
        actions.append(u.copy())
        states.append(m.state())
        rows.append(m.signals())
        for x in (m.d.xpos[m.ids],m.d.xquat[m.ids],m.d.contact.geom[:m.d.ncon],
                  m.d.contact.pos[:m.d.ncon],m.d.contact.dist[:m.d.ncon]):
            rawhash.update(x.nbytes.to_bytes(8,'little'))
            rawhash.update(x.tobytes())
    end = now()
    need(not active and end-t0<LIMIT,'deadline or missing hand-back')
    applied = np.stack(actions).astype('<f4')
    motion = dict(key=k,start=pin(initial),states=pin(states),raw=rawhash.hexdigest(),signals=rows,
                  commands=sha(applied.tobytes()),sim_us=round((float(m.d.time)-m.time)*1e6))
    return dict(key=k,front=sha(rgb),reads=1,brain=brain,skill=skill,owner=''.join(owners),z=z,
                clock=[end-t0,a-t0,b-a,c-b,end-c],motion=motion),applied


def replay(folder,i,j,side):
    import numpy as np
    k = key(i,j,side)
    need(folder.name==k==read(folder/'replay.spent')==read(folder/'issued.spent'),'wrong replay')
    with local.scene(folder,i,j,True) as (m,_,initial,_):
        tape = np.load(folder/'applied.npy',allow_pickle=False)
        need(tape.shape==(N,7) and tape.dtype==np.float32,'changed action format')
        out,_,elapsed = local.sim.execute(m,initial,k,None,tape)
        need(enc(out)==enc(read(folder/'measured.json')['motion']),'physical replay drift')
        return os.getpid(),pin(out),elapsed


def trial(root,procs,verifier,i,j,side):
    import mujoco as mj
    import numpy as np
    k = key(i,j,side)
    folder = root/k
    folder.mkdir()
    save(folder/'issued.spent',k)
    with local.scene(folder,i,j) as (m,text,initial,raw),mj.Renderer(m.m,height=256,width=256) as r:
        watchdog = Timer(125,terminate,(procs,))
        watchdog.start()
        try:
            row,actions = interact(procs,m,text,initial,raw,i,side,k,r)
        finally:
            watchdog.cancel()
    save(folder/'measured.json',row)
    with (folder/'applied.npy').open('xb') as out:
        np.save(out,actions,allow_pickle=False)
    save(folder/'replay.spent',k)
    pid,h,elapsed = verifier.submit(replay,folder,i,j,side).result(timeout=180)
    need(pid!=os.getpid(),'not independent')
    row.update(replay=h,replay_ns=elapsed)
    audit.recount(row,i,j,side)
    save(folder/'confirmed.json',row)
    return row


def permit(phase):
    previous = None if phase=='pilot' else pin(audit.verify('pilot'))
    return dict(phase=phase,plan=lock(),keys=[key(*t) for t in ordered(PHASES[phase])],previous=previous)


def dispatch(base,phase,launch,admission):
    """No SSH details in the public host. Site must control admission and prevent reissue."""
    grant = permit(phase)
    need(enc(grant)==enc(read(HERE/'release.json')) and not (HERE/(phase+'.json.gz')).exists() and
         base.is_absolute() and base.is_dir() and not base.is_relative_to(local.ROOT),'closed or wrong phase')
    directory,bank = fit_data(base)
    need(audit.mix(bank)==audit.mixtures(),'head splice drift')
    root = base/('MOR-369-'+phase+'-'+grant['plan'][:12])
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',grant)
    local.initialize(root)
    records = []
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=local.initialize,
                             initargs=(root,)) as verifier, endpoints(root,launch,directory,bank) as procs:
        for i,j,side in ordered(PHASES[phase]):
            admission()
            need(not (root/'STOP').exists() and grant==read(HERE/'release.json') and grant['plan']==lock(),
                 'stopped or authority drift')
            row = trial(root,procs,verifier,i,j,side)
            records.append(row)
            print('replayed',len(records),i,j,side,row['clock'][0]//1000000,'ms',flush=True)
            if len(records)%2==0:
                audit.both(records[-2:],i,j)
    need(grant==permit(phase),'changed plan')
    summary,_ = audit.summary(records,PHASES[phase])
    evidence = dict(phase=phase,plan=grant['plan'],records=records,summary=summary)
    save(root/'complete.json',evidence)
    print('verified',enc(summary).decode(),flush=True)


def publish(base,phase):
    grant = permit(phase)
    root = base/('MOR-369-'+phase+'-'+grant['plan'][:12])
    need(grant==read(root/'reserved.json')==read(HERE/'release.json'),'different dispatch')
    evidence = read(root/'complete.json')
    need(len(evidence['records'])==len(grant['keys']),'incomplete')
    for k,row in zip(grant['keys'],evidence['records'],strict=True):
        unit = root/k
        need(read(unit/'issued.spent')==read(unit/'replay.spent')==k==row['key'] and
             enc(read(unit/'confirmed.json'))==enc(row),'unknown or changed receipt')
    audit.packed(HERE/(phase+'.json.gz'),evidence)
    print(enc(audit.summary(audit.verify(phase),PHASES[phase])[0]).decode())


if __name__=='__main__':
    if sys.argv[1:2]==['--publish']:
        publish(Path(sys.argv[3]).resolve(),sys.argv[2])
    else:
        need(sys.argv[1:2]==['--permit'] and len(sys.argv)==3,'expected --permit PHASE')
        grant = permit(sys.argv[2])
        save(HERE/'release.json',grant)
        print(grant['plan'],grant['phase'],len(grant['keys']),pin(grant))
