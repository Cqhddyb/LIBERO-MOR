"""Fixed-route runtime check. Sensor delivery counts, not policy or task scores."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
from vla_diag_rua_deadline import CommandWindow, WallDeadline
from vla_diag_rua_hybrid import Frames
import vla_diag_rua_rebuild as bank
from vla_diag_rua_rebuild import encode, live, need, room, sensor, sha, skill
from physics135 import command_hash, pc

VERSION = 'atlas-rua-camera-budget-147-v1'
LIMIT = 14_000_000_000
MODES = ('repeat','cache')
BLACK = sha(bytes(256*256*3))


def roster(g):
    need(type(g) is int and g in range(20),'unregistered group')
    i = 4*g+(g//4+g%4)%4
    job = bank.reference()[0][i]
    return dict(version=VERSION,group=g,branch=i,source=job['key'],order=list(MODES[::1 if g%2==0 else -1]),
                cap_ns=LIMIT,horizon=280,interval=10,readers=3,black_front_at=140)


def publish(tick,camera,profile,rgb):
    need(profile=='public' and camera in sensor.CAMERAS,'unknown profile')
    return np.zeros_like(rgb) if tick==140 and camera==sensor.CAMERAS[0] else rgb


def writer(job,tick):
    return 'direct' if job['suffix']=='RETRY' and 240<=tick<260 else 'skill'


def capture_counts(requests,mode):
    q,r = divmod(requests,6)
    return 2*q+min(r,2) if mode=='cache' else requests


def prefix(tape,commands,states,n):
    return dict(requested=command_hash(tape[:n]),commands=command_hash(commands[:n]),states=sha(encode(states[:n])))


def reference(i):
    c = bank.reference()[1][i]['physical']['common']
    return {key:c[key] for key in ('requested','commands','states')}


def valid_digest(h):
    return isinstance(h,str) and re.fullmatch('[0-9a-f]{64}',h) is not None


def check_arm(i,mode,row):
    job,leaf = [a[i] for a in bank.reference()]
    n,r,d = (row[k] for k in ('ticks','requests','delivered'))
    end = row['end']
    need(mode==row['mode'] and mode in MODES and all(type(x) is int for x in (n,r,d)) and 0<=n<=280
         and 0<=d<=r<=174 and d<=6*(n//10+1),'sensor or motion counter drift')
    need(row['captures']==capture_counts(r,mode) and row['hits']==r-row['captures'],'invalid capture accounting')
    need(type(row['wall_ns']) is int and type(row['wait_ns']) is int and 0<=row['wait_ns']<=row['wall_ns'] and
         (row['wall_ns']<LIMIT)==(end=='complete'),'invalid clock or deadline')
    need(all(valid_digest(h) for h in row['views']) and len(row['views'])==capture_counts(d,'cache'),
         'missing frame evidence')
    for k,v in zip(live.TICKS,leaf['views'],strict=True):
        for cam,h in enumerate(v['rgb']):
            j = 2*(k//10)+cam
            if j<len(row['views']):
                need(row['views'][j]==(BLACK if k==140 and cam==0 else h),'wrong frame, transformation or camera')
    if end=='complete':
        need(n==280 and r==d==174,'incomplete terminal delivery')
    elif end in ('read','terminal'):
        need(n%10==0 and (n==280)==(end=='terminal') and d//6==n//10 and r-d in (0,1),'bad read cutoff')
    else:
        need(end in ('issue','step') and r==d and d%6==0 and 6<=d<=168 and
             0<=n-(d//6-1)*10<=(0 if end=='issue' else 10),'bad control cutoff')
    expected = sum(writer(job,t)=='skill' for t in range(0,n,10))
    need(row['grants']==row['returns'] and expected<=row['returns']<=expected+int(
         end=='step' and n%10==0 and n==(d//6-1)*10 and writer(job,n)=='skill'), 'missing hand-back')
    need(row['direct_ticks']==sum(writer(job,t)=='direct' for t in range(n)), 'incorrect direct control')
    p = row['prefix']
    need(set(p)==set(reference(i)) and all(valid_digest(x) for x in p.values()) and
         (n!=280 or p==reference(i)), 'command/state drift')
    need(set(row)==set('mode ticks end delivered requests captures hits wall_ns wait_ns views grants returns '
                       'direct_ticks prefix'.split()),'unrecognised field')


def check_pair(g,doc):
    label = roster(g)
    need(set(doc)=={'label','arms','replay'} and encode(doc['label'])==encode(label),'wrong pair')
    i = label['branch']
    for mode,row in zip(label['order'],doc['arms'],strict=True):
        check_arm(i,mode,row)
    a,b = doc['arms']
    common = min(len(a['views']),len(b['views']))
    need(a['views'][:common]==b['views'][:common],'delivery differed at common tick')
    if a['ticks']==b['ticks']:
        need(a['prefix']==b['prefix'],'same simulation time, different state')
    need(doc['replay']==dict(full=reference(i),arms=[dict(ticks=x['ticks'],prefix=x['prefix']) for x in (a,b)]),
         'independent replay differs from timed motion')
    return sha(encode(doc)+b'\n')


class Clock:
    first = None

    def __call__(self):
        self.last = monotonic_ns()
        if self.first is None:
            self.first = self.last
        return self.last


def state(env):
    return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())


def arm(env,renderer,i,mode,tape):
    job = bank.reference()[0][i]
    states,commands,views = [],[],[]
    initial = env.env._get_observations()

    def step(u):
        tick = len(states)+1
        need(u.tobytes()==tape[tick-1].tobytes(),'changed requested action')
        v = live.actuate(u,tick,job['fault'])
        commands.append(v.copy())
        obs,_,_,_ = env.env.step(v.copy())
        pc.check_sim_healthy(env)
        states.append(state(env))
        return obs

    def capture(cam):
        return sensor.observe(env,cam,renderer)['color']

    frames = Frames(capture,publish,version=VERSION,permissions={'public':sensor.CAMERAS},cache=mode=='cache')
    delivered = 0
    clock = Clock()
    host = CommandWindow('fixed command route',initial,step,budget=280,wall_ns=LIMIT,frames=frames,clock=clock)
    for tick in range(0,281,10):
        before = state(env)
        read = host.read_final if tick==280 else host.read
        try:
            for j in range(6):
                img = read(sensor.CAMERAS[j%2],frame=tick,profile='public')
                delivered += 1
                h = sha(img.tobytes())
                if j<2:
                    views.append(h)
                else:
                    need(h==views[-2+j%2],'same camera at the same tick changed')
                img.fill(19)
        except WallDeadline:
            end = 'terminal' if tick==280 else 'read'
            break
        finally:
            need(state(env)==before and host.tick==len(states)==tick,'sensor advanced physics')
        if tick==280:
            end = 'complete'
            break
        try:
            ticket = host.issue(writer(job,tick),10,frame=tick)
        except WallDeadline:
            end = 'issue'
            break
        record = host.submit(ticket,tape[tick:tick+10].tolist())
        need(record==host.status(ticket) and record['status'] in ('expired','completed') and
             record['executed']==host.tick-tick==record['acknowledged'],'unconfirmed motion')
        if record['wall_reached']:
            end = 'step'
            break
    n = host.tick
    grants = host.grants
    need(all(x['reason'] in ('completed','timeout') and x['end']<=n for x in grants) and
         len(states)==len(commands)==n,'unknown return or movement')
    row = dict(mode=mode,ticks=n,end=end,delivered=delivered,requests=frames.requests,captures=frames.captures,
               hits=frames.hits,wall_ns=clock.last-clock.first,wait_ns=frames.wait_ns,views=views,
               grants=len(grants),returns=sum(e['returned'] for e in grants),prefix=prefix(tape,commands,states,n),
               direct_ticks=n-sum(e['end']-e['start'] for e in grants))
    check_arm(i,mode,row)
    return row


def replay(env,job,tape,arms):
    # One controller-free full tape for the two timed prefixes. No sensor, worker, clock or ticket.
    states,commands = [],[]
    for t,u in enumerate(tape,1):
        applied = live.actuate(u,t,job['fault'])
        commands.append(applied.copy())
        env.env.step(applied.copy())
        pc.check_sim_healthy(env)
        states.append(state(env))
    return dict(full=prefix(tape,commands,states,280),arms=[dict(ticks=a['ticks'],
                prefix=prefix(tape,commands,states,a['ticks'])) for a in arms])


def execute(root,source,g,child):
    label = roster(g)
    i = label['branch']
    job = bank.reference()[0][i]
    folder = root/str(g)
    if child:
        need(skill.read(folder/'lock.json')==label and not (folder/'replay.json').exists(),'unregistered replay')
        arms = skill.read(folder/'arms.json')
    else:
        folder.mkdir()
        skill.save(folder/'lock.json',label)
        arms = []
    bank.digest(source,i)
    tape = np.load(source/f'tree{g}'/job['key']/'requests.npy',allow_pickle=False)
    need(command_hash(tape)==reference(i)['requested'],'changed input')
    t = skill.trial(job['init'],job['route'])
    for mode in (['replay'] if child else label['order']):
        p = folder/mode
        p.mkdir()
        skill.admission.task_file(t.scene,t.init,t.goal,p)
        env = pc.smoke.handover_from(t,p,None,room.PROOF)
        try:
            if child:
                verified = replay(env,job,tape,arms)
                check_pair(g,dict(label=label,arms=arms,replay=verified))
                skill.save(folder/'replay.json',verified)
                return
            import mujoco as mj
            model = env.sim.model._model
            model.vis.quality.offsamples = 0
            with mj.Renderer(model,height=256,width=256) as renderer:
                row = arm(env,renderer,i,mode,tape)
            skill.save(p/'measured.json',row)
            arms.append(row)
        finally:
            env.close()
    skill.save(folder/'arms.json',arms)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--bank',str(source),
                    '--replay',str(g)],check=True,timeout=150)
    doc = dict(label=label,arms=arms,replay=skill.read(folder/'replay.json'))
    pin = check_pair(g,doc)
    skill.save(folder/'pair.json',doc)
    print(g,pin,[(x['mode'],x['ticks'],x['end'],x['delivered']) for x in arms],flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--bank',type=Path,required=True)
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument('--pilot',action='store_true')
    which.add_argument('--finish',metavar='PILOT_SHA256')
    which.add_argument('--replay',type=int,choices=range(20))
    a = ap.parse_args()
    root,source = a.root.resolve(),a.bank.resolve()
    skill.verify_files(True)
    if a.replay is not None:
        return execute(root,source,a.replay,True)
    if a.pilot:
        root.mkdir()
    else:
        need(check_pair(0,skill.read(root/'0/pair.json'))==a.finish and
             {p.name for p in root.iterdir()}=={'0','pilot'},'missing pilot or previously attempted')
    marker = root/('pilot' if a.pilot else 'finish')
    marker.mkdir()
    need(skill.configure(marker)==skill.prior()['stack'],'simulator drift')
    sensor.software_device()
    skill.jaw.verify_robot()
    for g in (range(1) if a.pilot else range(1,20)):
        execute(root,source,g,False)


if __name__=='__main__':
    main()
