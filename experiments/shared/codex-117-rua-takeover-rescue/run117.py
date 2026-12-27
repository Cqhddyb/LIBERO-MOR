"""No model. Apply a missing suffix once per distinct command/state prefix and judge all requested goals."""
from __future__ import annotations

import argparse
import asyncio
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-116-rua-live-takeover'))
from peer116 import Hybrid, command_hash, control, encode, live, need, pc, sha

PROTOCOL = 'codex-117-rua-takeover-rescue-v1'
ACTIONS = ('direct','delegate')


def key(source,action):
    need(action in ACTIONS,'unknown action')
    return sha(encode([PROTOCOL,live.JAW,source['init'],source['prefixes'],source['tools'],source['fault'],action]))


def trajectory(job,env,tape,plans=None):
    replay = plans is None
    source = job['source']
    act = job['action']
    need(job['key']==key(source,act),'unregistered motion')
    need(tape.shape==(280,7) and tape.dtype==np.float32 and np.isfinite(tape).all() and np.abs(tape).max()<=1,
         'invalid source commands')
    if not replay:
        need(command_hash(tape)==source['requested'], 'source request tape mismatch')
    goals = job['goals']
    trial = pc.request(source['init'],goals[0])
    raw = env.env._get_observations()
    states,commands,requests,codes = [],[],[],[]
    observers = {g:pc.TransferRecorder(env,trial.scene_id,g,pc.N) for g in goals}
    rec = observers[goals[0]]

    def step(u):
        nonlocal raw
        tick = len(states)+1
        requests.append(u.copy())
        v = live.actuate(u,tick,source['fault'])
        commands.append(v.copy())
        raw,_,_,_ = env.env.step(v.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        for meter in observers.values():
            meter.tick(v[-1])
        if tick>270:
            codes.append(pc.atom_codes(env,rec,trial.scene))
        return raw

    def prefix(tick):
        return [command_hash(commands[:tick]),sha(encode(states[:tick]))]

    if replay:
        for row in tape:
            step(row)
    else:
        host = Hybrid('frozen takeover branch',raw,step,budget=pc.N)
        for start,end in ((0,140),(140,240)):
            with host.delegate(end-start,frame=start) as lease:
                for k in range(start,end,20):
                    host.submit(tape[k:k+20].tolist(),frame=k,lease=lease)
        need(host.owner=='direct' and host.tick==240 and command_hash(requests)==command_hash(tape[:240])
             and all(prefix(k)==source['prefixes'][str(k)] for k in (140,220,240)),'unmatched prefix before fork')
        for goal,meter in observers.items():
            obj = live.bank.inst(trial.scene.assignments(goal)[0][0])
            need(meter.fingers[239].get(obj,0)==job['masks'][goal], 'different target contact')
        word = 'RETRY' if act=='direct' else 'RETRACT'
        targets = live.segment(plans,source['tools']+[word],[],rec.gripper[-1])
        if act=='direct':
            control.takeover(host,list(control.OPEN))
            targets = targets[1:]
        with host.delegate(20*len(targets),frame=host.tick) as lease:
            def write(u):
                host.submit([u.tolist()],frame=host.tick,lease=lease)
                return raw
            servo = pc.Exam('fixed retreat',raw,write,budget=pc.N,rgb=False)
            asyncio.run(live.execute(servo,targets,0,[]))
        need(host.owner=='closed' and all(e['returned'] and e['reason']=='completed' for e in host.events),
             'incomplete return')
    need(len(states)==280 and (act!='direct' or command_hash(commands[240:260])==command_hash([control.OPEN]*20)),
         'incomplete motion or corrupted override')
    applied = np.asarray(commands,dtype='<f4')
    asked = np.asarray(requests,dtype='<f4')
    common = dict(commands=command_hash(applied),states=sha(encode(states)),requested=command_hash(asked),
                  changed=(np.flatnonzero(np.any(applied!=asked,axis=1))+1).tolist(),
                  grip_blocks=[int(x[-1]) for x in commands[19::20]],
                  held=sorted(k for k,m in rec.fingers[239].items() if m==3),
                  prefixes={str(k):prefix(k) for k in (140,220,240)},endpoint=pc.terminal_readout(codes,None))
    results = {}
    for goal,meter in observers.items():
        obj = live.bank.inst(trial.scene.assignments(goal)[0][0])
        proc = meter.finish()
        need(proc.pop('clock')['full']['complete_calls']==0, 'unexpected model request')
        results[goal] = dict(**common,process=proc,target_mask=meter.fingers[239].get(obj,0),
                             motion=pc.motion([p[:3] for p in meter.poses[obj]],meter.fingers,obj))
    result = dict(key=job['key'],action=act,outcomes=results,requested_prefix=command_hash(asked[:240]),
                  first_tail_block=command_hash(applied[240:260]))
    return result,asked


def verify(job,r):
    s = job['source']
    need(r['key']==job['key']==key(s,r['action']) and set(r['outcomes'])==set(job['goals']), 'branch identity')
    need(r['requested_prefix']==s['requested_prefix'] and r['action']==job['action'], 'different request prefix')
    if r['action']=='direct':
        need(r['first_tail_block']==command_hash([control.OPEN]*20), 'different direct override')
    streams = set()
    for goal,p in r['outcomes'].items():
        want = 1 if s['fault'] and r['action']=='delegate' else -1
        need(p['prefixes']==s['prefixes'] and p['target_mask']==job['masks'][goal] and p['held']==s['held'] and
             p['grip_blocks']==s['grip_blocks']+[want,want] and p['changed']==(list(range(221,241)) if s['fault'] else []),
             'different opportunity or execution')
        terminal = p['process']['terminal']
        end = p['endpoint']
        need(terminal['horizon']==280 and terminal['goal_maintained']==end['predicates'][goal] and
             end==pc.terminal_readout([[int(x) for x in v] for v in zip(*end['window'],strict=True)],None),
             'bad independent endpoint')
        streams.add((p['states'],p['commands'],p['requested']))
    need(len(streams)==1, 'goals changed control')
    if job['known_motion'] is not None:
        need(list(next(iter(streams)))==job['known_motion'],'rejudging changed a known motion')


def read_source(roots,key):
    paths = [d/key/'requested.npy' for d in roots if (d/key/'requested.npy').is_file()]
    need(len(paths)==1,'missing or ambiguous parent')
    return np.load(paths[0],allow_pickle=False)


def run(root,job,index,*,source=None,plans=None):
    folder = root/job['key']
    replay = source is None
    t = pc.request(job['source']['init'],job['goals'][0])
    if replay:
        need(not (folder/'replay.json').exists(),'existing replay')
        tape = np.load(folder/'requests.npy',allow_pickle=False)
    else:
        tape = read_source(source,job['source']['key'])
        folder.mkdir()
        live.save(folder/'lock.json',job)
        with (folder/'episode.bddl').open('xb') as f:
            f.write(t.scene.compile(t.init,t.goal)[1].encode())
    env = pc.smoke.handover(t,folder,None)
    try:
        primary,requests = trajectory(job,env,tape,plans)
        verify(job,primary)
    finally:
        env.close()
    if replay:
        need(encode(primary)+b'\n'==(folder/'primary.json').read_bytes(),'independent replay mismatch')
        live.save(folder/'replay.json',sha(encode(primary)))
        return
    live.save(folder/'primary.json',primary)
    with (folder/'requests.npy').open('xb') as f:
        np.save(f,requests,allow_pickle=False)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),str(root),'--replay',str(index)],check=True,timeout=150)
    token = json.loads((folder/'replay.json').read_bytes())
    need(token==sha(encode(primary)),'replay missing')
    live.save(folder/'receipt.json',dict(primary=primary,replay=token))
    print('verified',index+1,flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--source',type=Path,nargs='+')
    ap.add_argument('--vision',type=Path)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--replay',type=int)
    mode.add_argument('--stop',type=int)
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU-only')
    root = args.root.resolve()
    spec = json.loads((HERE/'freeze.json').read_bytes())
    jobs = spec['jobs']
    need(spec['protocol']==PROTOCOL and len({j['key'] for j in jobs})==len(jobs), 'invalid roster')
    if args.replay is not None:
        need(0<=args.replay<len(jobs) and not args.source and not args.vision,'unexpected replay')
        return run(root,jobs[args.replay],args.replay)
    need(args.stop in (1,len(jobs)) and args.source and args.vision, 'first one, then the full panel')
    if not root.exists():
        root.mkdir()
        need(live.configure(root)==live.prior()['stack'],'different stack')
        live.save(root/'lock.json',sha(encode(spec)))
    else:
        need(json.loads((root/'lock.json').read_bytes())==sha(encode(spec)),'different schedule')
        os.environ['LIBERO_CONFIG_PATH']=str(root/'config')
        need(all(version(n)==v for n,v in live.prior()['stack'].items()),'different stack')
    pins = live.source_pins()
    plans = {i:live.programs(args.vision/f'vision{i}.json',pins[i]) for i in (0,1)}
    for i,j in enumerate(jobs[:args.stop]):
        folder = root/j['key']
        if folder.exists():
            need((folder/'receipt.json').is_file(), 'unsettled job; investigate')
            r = json.loads((folder/'receipt.json').read_bytes())
            verify(j,r['primary'])
            need(r['replay']==sha(encode(r['primary'])),'unverified earlier branch')
            continue
        need(i>0 or args.stop==1, 'pilot required')
        run(root,j,i,source=args.source,plans=plans[j['source']['init']])


if __name__=='__main__':
    main()
