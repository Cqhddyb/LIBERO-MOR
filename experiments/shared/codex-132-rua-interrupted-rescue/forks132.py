"""One supplemental 40-tick action per distinct interrupted history, or tape-only rejudgment.

Adapted from the 117 controller. Workspace, input tape and tool estimates are bound to 131.
"""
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
sys.path.insert(0,str(HERE.parent/'codex-131-rua-living-hybrid'))
import physics131 as room
from physics131 import encode, live, need, pc, sha, skill
from peer116 import Hybrid, command_hash, control

PROTOCOL = 'rua-living-interrupted-rescue-v1'
ACTIONS = ('direct','delegate')


def key(source,action):
    need(action in ACTIONS and source['fault'] is True,'only interrupted branches')
    i = source['init']
    need(type(i) is int and 0 <= i < 5 and len(source['tools']) == 2 and
         all(x in live.wire.OPTIONS[j] for j,x in enumerate(source['tools'])), 'unavailable skill')
    return sha(encode([room.sim.PROTOCOL, room.sim.PROFILE, skill.PIN, room.ESTIMATES[i]['prediction'],
                       skill.SCENE.start(i)['start_id'], source['prefixes'],source['requested_prefix'],
                       source['tools'],source['fault'],action,40]))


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
    trial = skill.trial(source['init'],goals[0])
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
    need(r['action']=='direct' or r['first_tail_block']!=command_hash([control.OPEN]*20), 'unrecorded takeover')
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
    t = skill.trial(job['source']['init'],job['goals'][0])
    if replay:
        need(not (folder/'replay.json').exists() and skill.read(folder/'lock.json')==job,'existing or wrong replay')
        tape = np.load(folder/'requests.npy',allow_pickle=False)
    else:
        index_key = job['source']['key'] if job['known_motion'] is None else job['reuse']
        tape = read_source(source,index_key)
        if job['known_motion'] is not None:
            need(plans is None and command_hash(tape)==job['known_motion'][2], 'expected factual tape only')
        else:
            need(plans is not None,'missing frozen skill')
        need(command_hash(tape[:240]) == job['source']['requested_prefix'],'changed original prefix')
        folder.mkdir()
        live.save(folder/'lock.json',job)
        with (folder/'episode.bddl').open('xb') as f:
            f.write(t.scene.compile(t.init,t.goal)[1].encode())
    env = pc.smoke.handover_from(t,folder,None,room.PROOF)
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
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--replay',str(index)],check=True,timeout=150)
    token = json.loads((folder/'replay.json').read_bytes())
    need(token==sha(encode(primary)),'replay missing')
    live.save(folder/'receipt.json',dict(primary=primary,replay=token))
    print('verified',index+1,flush=True)


def scan(roots):
    """Only tape digests leave the simulator. No inference, reset or scoring here."""
    pins = {}
    for case in room.PLAN[1::2]:
        paths = [r/case.key/'receipt.json' for r in roots if (r/case.key/'receipt.json').is_file()]
        need(len(paths)==1 and case.fault,'missing or ambiguous parent')
        item = skill.read(paths[0])
        room.sim.validate_route(case,item)
        row = item['row']
        tape = read_source(roots,case.key)
        need(tape.dtype==np.float32 and tape.shape==(280,7) and row['key']==case.key and
             row['replay']==sha(encode(row['physical'])) and command_hash(tape)==row['physical']['requested'],
             'wrong factual source')
        pins[case.key] = dict(requested=command_hash(tape),prefix=command_hash(tape[:240]))
    need(len(pins)==20,'partial panel')
    return pins


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--source',type=Path,nargs='+')
    ap.add_argument('--dev',type=Path)
    ap.add_argument('--transfer',type=Path)
    ap.add_argument('--pin')
    ap.add_argument('--pilot')
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--scan',action='store_true')
    mode.add_argument('--replay',type=int)
    mode.add_argument('--stop',type=int)
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    root = args.root.resolve()
    if args.scan:
        need(args.source and not root.exists(),'fresh pin file required')
        live.save(root,scan(args.source))
        return
    spec = skill.read(HERE/'freeze.json')
    pin = sha(encode(spec)+b'\n')
    jobs = spec['jobs']
    need(spec['protocol']==PROTOCOL and len({j['key'] for j in jobs})==len(jobs) and
         all(j['key']==key(j['source'],j['action']) for j in jobs),'invalid motion roster')
    if args.replay is not None:
        need(0<=args.replay<len(jobs) and not args.source and not args.dev and not args.transfer and
             skill.read(root/'lock.json')==pin,'unexpected replay')
        return run(root,jobs[args.replay],args.replay)
    need(args.pin==pin and args.stop in (1,len(jobs)) and args.source and args.dev and args.transfer,
         'expect frozen roster, one pilot then full batch')
    skill.verify_files(True)
    need(scan(args.source)==spec['pins'],'different tapes')
    if args.stop==1:
        root.mkdir()
        need(live.configure(root)==live.prior()['stack'],'stack changed')
        live.save(root/'lock.json',pin)
    else:
        need(skill.read(root/'lock.json')==pin and
             all(version(n)==v for n,v in live.prior()['stack'].items()),'different schedule or stack')
        os.environ['LIBERO_CONFIG_PATH']=str(root/'config')
        need(not any((root/j['key']).exists() for j in jobs[1:]),'unresolved work')
    for i,j in enumerate(jobs[:args.stop]):
        if i==0 and args.stop>1:
            r = skill.read(root/j['key']/'receipt.json',args.pilot)
            need(args.pilot and r['replay']==sha(encode(r['primary'])),'wrong pilot')
            verify(j,r['primary'])
            continue
        layout = j['source']['init']
        source = args.transfer if layout else args.dev
        plans = None if j['known_motion'] is not None else live.programs(source/f'vision{layout}.json',
                                                                        room.ESTIMATES[layout]['prediction'])
        run(root,j,i,source=args.source,plans=plans)


if __name__=='__main__':
    main()
