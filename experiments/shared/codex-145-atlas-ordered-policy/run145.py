"""Clean fixture lockstep trials. One trusted worker, four fresh resets, no hidden inputs."""
from __future__ import annotations

import argparse
from functools import lru_cache
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-144-atlas-inward-fixtures'))
import gate144 as geom
from gate144 import art,g,encode,need,read,save,sha
from gate110 import base
from resume110 import exclusive,policy_profile
from vla_diag_atlas_session import channels,policy_worker
from vla_diag_atlas_metrics import EpisodeClock,clock_report
import vla_diag_atlas_fixture_metrics as metrics

VERSION = 'atlas-ordered-lockstep-v1'
GATE = 'de42177b79e21fece8fbcb24f002748d1b8f9838dbbcf4cb33213b527678ffac'
PROFILE = '3eaf19a0626654b8828d4c24053db78e64c9e639edb8b5259f2c5afe10c0d181'
N = g.BUDGET
H = 12
STEPS = list(range(1,N+1,H))
FIELDS = '0123456789abcdefghijklmnopqrstuv'


@lru_cache(None)
def proof():
    doc = geom.verify(geom.HERE/'admission.json')
    need(sha(encode(doc))==GATE and doc['groups']==list(range(12)),'admission drift')
    return doc


def schedule():
    native = base.locked()
    profile = read(g.ATLAS/'tbd_native_gate.json')
    need(sha(encode(profile))==PROFILE and native['horizon']==H and len(STEPS)==47,'unknown response profile')
    rows = []
    for j in geom.locked()['jobs']:
        i = j['slot']
        need(j['group']==i//4 and i//4 in proof()['groups'],'not eligible')
        key = dict(protocol=VERSION,bddl=j['bddl_sha256'],start=j['start_id'],seed=j['seed'],
                   prompt=j['instruction'],control_hz=20,budget=N,condition='clean',**native['identity'])
        rows.append(dict(slot=i,key=sha(encode(key)),request=j['request_id']))
    keys = {r['key'] for r in rows}
    need(len(keys)==48 and not keys.intersection(native['keys']),'duplicate job')
    return dict(version=VERSION,admission=GATE,profile=PROFILE,budget=N,horizon=H,identity=native['identity'],jobs=rows)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(schedule())==encode(plan),'dispatch changed')
    return plan


def trial(i):
    need(type(i) is int and 0<=i<48 and i//4 in proof()['groups'],'unregistered request')
    s,pair = geom.panels()[i//4]
    actions = g.requests(pair)[i%4]
    m = s.compile(actions)[0]
    job = locked()['jobs'][i]
    need(job['request']==m['request_id'] and job['slot']==i,'wrong request')
    return s,pair,actions,m['instruction'],job['key']


def handover(i,folder,egl):
    s,_,actions,_,_ = trial(i)
    ref = proof()['rows'][i//4]
    expected = (ref['cpu']['handover'] if egl is None else ref['gpu'])[i%4]
    env,row = geom.reset(s,actions,folder,egl,existing=egl is None)
    try:
        need(encode(row)==encode(expected),'handover did not match the actual branch')
        return env,row
    except BaseException:
        env.close()
        raise


class Observer:
    """Private full-state judge. Never send an object reference or the task ID to the worker."""
    def __init__(self,env,s,addresses):
        self.m,self.d = env.sim.model._model,env.sim.data._data
        self.robot = geom.owners(env,s)
        self.bystander = env.env.obj_body_id[s.scene.bystander+'_1']
        self.xyz = self.d.xpos[self.bystander].copy()
        self.up = self.vertical()
        self.mm,self.deg = 0.,0.
        roots = [int(self.m.jnt_bodyid[np.flatnonzero(self.m.jnt_qposadr==i).item()]) for i in addresses]
        need(len(set(roots))==4 and [self.robot[r] for r in roots]==['cabinet']*3+['stove'],'wrong joint owners')
        self.mask = [0]*self.m.nbody
        for k in range(1,self.m.nbody):
            self.mask[k] = (16 if self.robot[k]=='bystander' else
                            1<<roots.index(k) if k in roots else self.mask[self.m.body_parentid[k]])

    def vertical(self):
        u = self.d.xmat[self.bystander].reshape(3,3)[2].copy()
        need(abs(np.linalg.norm(u)-1)<1e-5,'invalid rotation')
        return u/np.linalg.norm(u)

    def tick(self):
        mm = float(1000*np.linalg.norm(self.d.xpos[self.bystander]-self.xyz))
        deg = float(np.degrees(np.arccos(np.clip(self.up@self.vertical(),-1.,1.))))
        need(np.isfinite(mm) and np.isfinite(deg),'nonfinite effect')
        self.mm,self.deg = max(self.mm,mm),max(self.deg,deg)
        hit = 0
        for a,b in self.d.contact.geom[:self.d.ncon]:
            u,v = self.m.geom_bodyid[a],self.m.geom_bodyid[b]
            if self.robot[u]=='robot':
                hit |= self.mask[v]
            if self.robot[v]=='robot':
                hit |= self.mask[u]
        return FIELDS[hit]


def native_truth(e,s,pair,q):
    truth = art.joint_truth(q)
    sites = e.fixtures_dict['flat_stove_1'].object_properties['vis_site_names']
    before = sites.copy()
    try:
        for op in pair:
            need(bool(e._eval_predicate(s.scene.predicate(op)))==truth[op],'native predicate drift')
    finally:
        sites.clear()
        sites.update(before)
    return str(int(truth[pair[0]])+2*int(truth[pair[1]]))


def packet(raw,spec,prompt):
    need(spec['uses_language'] and spec['uses_proprio'] and spec['native_replan_horizon']==H and
         spec['rgb_views']==[v+'_image' for v in g.cam.VIEWS],'unsupported policy profile')
    return dict({name:raw[name] for name in channels(spec)},instruction=prompt)


def action_hash(actions):
    return sha(actions.astype('<f4',copy=False).tobytes())


def compact_clock(clock):
    report = clock_report(clock,N,None)['full']
    need(report['complete_calls']==len(STEPS) and report['inflight_calls']==0 and
         clock['blocked_ns']==clock['requests_ns'] and
         all(clock['wall_ns'][t-1]<=a<b<=clock['wall_ns'][t] for t,(a,b) in
             zip(STEPS,clock['requests_ns'],strict=True)),'unmatched timing')
    return dict(wall_ns=clock['wall_ns'][-1]-clock['wall_ns'][0],
                request_ns=[b-a for a,b in clock['requests_ns']],sim_s=report['sim_s'])


def episode(i,env,row,*,client=None,replay=None):
    need((client is None)!=(replay is None),'choose live or replay')
    s,pair,actions,prompt,key = trial(i)
    addresses = row['state']['joints']
    observer = Observer(env,s,addresses)
    calls,tape,path,states,truth,contact = [],[],[],[],[],[]
    online = clock = None
    if client is not None:
        client.reset()
        raw = env.env._get_observations()
        initial = packet(raw,client.spec,prompt)
        need(all(sha(initial[v+'_image'].tobytes())==h for v,h in row['view']['rgb'].items()),'policy RGB mismatch')
        online = dict(first_input=sha(base.gate.packet(initial,client.spec)),
                      without_text=sha(base.gate.packet(dict(initial,instruction=''),client.spec)))
        clock = EpisodeClock()
        clock.mark(observer.d.time)
    else:
        need(replay.shape==(N,7) and replay.dtype==np.float32 and np.isfinite(replay).all() and
             np.abs(replay).max()<=1,'wrong action tape')
    for t in range(1,N+1):
        if client is not None:
            if not client.queue:
                view = packet(raw,client.spec,prompt)
                chunk,_ = clock.synchronous(client.predict,view)
                client.queue.extend(chunk)
                calls.append(t)
            u = client.queue.popleft().copy()
        else:
            u = replay[t-1].copy()
        tape.append(u.copy())
        raw,digest,q = g.step(env,u,addresses)
        states.append(digest)
        path.append(q)
        truth.append(native_truth(env.env,s,pair,q))
        contact.append(observer.tick())
        if clock is not None:
            clock.mark(observer.d.time)
    if client is not None:
        need(calls==STEPS and len(client.queue)==4,'chunk schedule')
        online.update(query_ticks=calls,clock=compact_clock(clock.fields()))
    c = np.stack(tape)
    need(c.shape==(N,7) and c.dtype==np.float32 and np.isfinite(c).all() and np.abs(c).max()<=1,'invalid commands')
    numeric = art.score(s,actions,row['state']['q30'],path,horizon=N)
    events = dict(truth=''.join(truth),contact=''.join(contact),unrequested=numeric['unrequested_excursions'],
                  max_mm=observer.mm,max_deg=observer.deg)
    score = metrics.score(pair,actions,events,horizon=N)
    need(encode(numeric)==encode(score['task']),'numeric and thresholded scores differ')
    physical = dict(key=key,states=sha(encode(states)),joints=sha(np.asarray(path,dtype='<f8').tobytes()),
                    prefix=action_hash(c[:H]),commands=action_hash(c),events=events,score=score)
    return c,physical,online,clock.fields() if clock is not None else None


def verify(i,receipt):
    _,pair,actions,_,key = trial(i)
    need(set(receipt)=={'slot','gate','profile','physical','online','replay','exclusive'} and
         receipt['slot']==i and receipt['gate']==GATE and receipt['profile']==PROFILE and
         type(receipt['exclusive']) is bool,'receipt identity')
    p,o = receipt['physical'],receipt['online']
    need(set(p)=={'key','states','joints','prefix','commands','events','score'} and p['key']==key and
         all(g.digest(p[k]) for k in ['states','joints','prefix','commands']) and
         sha(encode(p))==receipt['replay'] and
         encode(p['score'])==encode(metrics.score(pair,actions,p['events'],horizon=N)),'unverified trial')
    need(set(o)=={'first_input','without_text','query_ticks','clock'} and o['query_ticks']==STEPS and
         g.digest(o['first_input']) and g.digest(o['without_text']) and o['first_input']!=o['without_text'],'policy inputs')
    t = o['clock']
    need(set(t)=={'wall_ns','request_ns','sim_s'} and type(t['wall_ns']) is int and
         len(t['request_ns'])==len(STEPS) and all(type(v) is int and v>0 for v in t['request_ns']) and
         t['wall_ns']>sum(t['request_ns']) and abs(t['sim_s']-N/20)<1e-7,'clock drift')
    return receipt


def quartet(k,rows):
    need(type(k) is int and k in proof()['groups'] and len(rows)==4,'invalid group')
    for i,r in enumerate(rows,4*k):
        verify(i,r)
    need(len({r['online']['without_text'] for r in rows})==1 and
         len({r['online']['first_input'] for r in rows})==4,'not a matched quartet')
    return sha(encode(rows))


def replay(root,i):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    folder = root/trial(i)[-1]
    need(read(folder/'attempt.json')==dict(slot=i,gate=GATE,profile=PROFILE),'not registered')
    need(g.configure(folder)==g.prior()['stack'] and g.assets()==26,'software drift')
    primary = read(folder/'primary.json')
    commands = np.load(folder/'actions.npy',allow_pickle=False)
    env,row = handover(i,folder,None)
    try:
        trace,physical,_,_ = episode(i,env,row,replay=commands)
    finally:
        env.close()
    need(np.array_equal(commands,trace) and encode(physical)==encode(primary['physical']) and
         compact_clock(primary['clock'])==primary['online']['clock'],'replay mismatch')
    save(folder/'replay.json',sha(encode(physical)))


def execute(root,i,client,egl,gpu):
    folder = root/trial(i)[-1]
    folder.mkdir()
    identity = dict(slot=i,gate=GATE,profile=PROFILE)
    save(folder/'attempt.json',identity)
    env,row = handover(i,folder,egl)
    try:
        actions,physical,online,clock = episode(i,env,row,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    isolated = exclusive(client,gpu)
    with (folder/'actions.npy').open('xb') as f:
        np.save(f,actions,allow_pickle=False)
    save(folder/'primary.json',dict(physical=physical,online=online,clock=clock))
    cp = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for k in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE'):
        cp.pop(k,None)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i)],
                   env=cp,check=True,timeout=240)
    result = dict(**identity,physical=physical,online=online,replay=read(folder/'replay.json'),
                  exclusive=isolated and exclusive(client,gpu))
    save(folder/'receipt.json',verify(i,result))
    print('verified',i,result['replay'],flush=True)
    return result


def run(args):
    root = args.run.resolve()
    root.mkdir(parents=True,exist_ok=True)
    locked()
    groups = [0] if args.phase=='pilot' else list(range(1,12))
    if args.phase=='rest':
        pilot = read(root/'group-0.json')
        need(args.pin==quartet(0,pilot) and all(r['exclusive'] for r in pilot),'pilot not signed')
    else:
        need(args.pin is None,'unexpected pin')
    remaining = []
    for k in groups:
        path = root/f'group-{k}.json'
        if path.exists():
            done = read(path)
            quartet(k,done)
            need(all(verify(r['slot'],read(root/r['physical']['key']/'receipt.json'))==r for r in done),'mismatched receipt')
        else:
            remaining.append(k)
    if not remaining:
        return
    phase = root/f'{args.phase}-{args.attempt}'
    phase.mkdir()
    save(phase/'groups.json',remaining)
    need(g.configure(phase)==g.prior()['stack'] and g.assets()==26,'stack drift')
    adapter = base.gate.NATIVE.entry
    with g.cam.exclusive_device(args.gpu) as egl,policy_worker(adapter,args.worker_python,args.dependencies) as client:
        base.gate.handshake(client.info,adapter.read_bytes(),base.gate.NATIVE)
        client.smoke_check()
        need(exclusive(client,args.gpu),'device busy')
        profile = policy_profile(client)
        save(phase/'synthetic.json',profile)
        need(sha(encode(profile))==PROFILE,'synthetic response mismatch')
        print('profile',PROFILE,flush=True)
        for k in remaining:
            rows = []
            for i in range(4*k,4*k+4):
                folder = root/trial(i)[-1]
                if folder.exists():
                    result = verify(i,read(folder/'receipt.json'))  # No retry on an unresolved key.
                else:
                    need(exclusive(client,args.gpu),'busy before dispatch')
                    result = execute(root,i,client,egl,args.gpu)
                rows.append(result)
                need(result['exclusive'],'shared device; keep the receipt and stop')
            digest = quartet(k,rows)
            save(root/f'group-{k}.json',rows)
            print('quartet',k,digest,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies',type=Path)
    ap.add_argument('--phase',choices=('pilot','rest'),default='pilot')
    ap.add_argument('--pin')
    ap.add_argument('--attempt',type=int,default=0)
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',schedule())
        print(sha(encode(locked())))
    elif args.replay:
        replay(args.replay.resolve(),args.slot)
    else:
        run(args)
