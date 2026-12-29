"""One registered pilot pair only. No implicit authorization, retries or partial scores."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan254 as panel
from plan254 import HERE, HORIZONS, age, branch, encode, need, pin, read, save, sha
import run199 as tbd
from run201 import admission, configure, gate, prior, runner, sim, verify_assets
from vla_diag_atlas_metrics import clock_report
from vla_diag_atlas_device import exclusive_device

PLAN = '702aef7eaca1073bb194cdaf4fc9910509e07929d323eadff74d5573d2c2ea2a'
DEVICE = '6671380cb748a91ec002586db35bbf89da98450c7700837bee822475287d685d'
PROFILES = dict(tbd=tbd.PROFILE,molmo=panel.base.source.molmo.PROFILE)


def slots(name):
    need(name in HORIZONS,'unsupported controller')
    return [0,1,2] if name=='tbd' else [3,4,5]


def permit():
    return dict(schema='atlas-age-pilot-v1',plan=PLAN,profiles=PROFILES,device=DEVICE,
                slots={n:slots(n) for n in HORIZONS})


def authorize(root,name,release):
    need(age.valid(release) and pin(permit())==release and panel.locked()[1]==PLAN,'grant mismatch')
    grant = HERE/'grant-pilot.json'
    need(grant.is_file() and not grant.is_symlink() and pin(read(grant))==release,'no pilot grant')
    need(not (HERE/'pilot.json').exists() and not (root/name).exists() and not (root/name).is_symlink(),
         'attempted, sealed or unresolved session')
    return slots(name)


def hardware(gpu):
    r = subprocess.check_output(['nvidia-smi','-i',str(gpu),'--query-gpu=name,driver_version',
                                 '--format=csv,noheader'],text=True,timeout=15).splitlines()
    need(len(r)==1 and pin(r[0].split(', '))==DEVICE,'unexpected device class')


def evidence(tape,blocks,states,ref,h):
    calls = len(range(1,281,h))
    need(tape.dtype==blocks.dtype==np.dtype('<f4') and tape.shape==(280,7) and blocks.shape==(calls,h,7)
         and np.isfinite(blocks).all() and abs(blocks).max()<=1 and
         blocks.reshape(-1,7)[:280].tobytes()==tape.tobytes(),'invalid native actions')
    need(len(states)==280 and all(map(age.valid,states)) and pin(states[:120])==ref['states'] and
         sha(tape[:120].tobytes())==ref['prefix'],'original prefix differs')
    return dict(states=ref['states'],prefix=ref['prefix'],block=sha(tape[120:120+h].tobytes()),
                later=sha(tape[120+h:].tobytes()),after=sha(tape[120:].tobytes()),native=sha(blocks.tobytes()))


def clock(fields,online,h,first):
    queries = list(range(1,281,h))
    costs = online['worker_ms']
    need(online['query_ticks']==queries and online['changed_frames']==online['changed_queries']==[] and
         len(costs)==len(queries) and np.isfinite(costs).all() and min(costs)>0 and
         fields['blocked_ns']==fields['requests_ns'] and len(fields['requests_ns'])==len(queries) and
         all(fields['wall_ns'][i-1]<=a<b<=fields['wall_ns'][i] for i,(a,b) in
             zip(queries,fields['requests_ns'],strict=True)) and
         pin(clock_report(fields,280,first))==pin(online['clock']),'clock, worker or query evidence differs')
    return dict(query_ticks=queries,clock=online['clock'],worker_ms_p50_p95=np.percentile(costs,[50,95]).tolist())


def verify_public_clock(online,h,first):
    need(set(online)=={'query_ticks','worker_ms_p50_p95','clock'} and
         set(online['clock'])=={'full','first_strict'},'missing control or first event clock')
    p50,p95 = online['worker_ms_p50_p95']
    need(0<p50<=p95 and np.isfinite(p95),'nonpositive worker timing')
    for k,t in (('full',280),('first_strict',first)):
        c = online['clock'][k]
        if t is None:
            need(c is None,'clock without an event')
            continue
        need(c['ticks']==t and c['complete_calls']==len(range(1,t+1,h)) and
             c['inflight_calls']==c['nonblocking_inflight_s']==0 and
             0<c['request_sum_s']==c['request_union_s']==c['blocked_s']<c['wall_s'] and
             abs(c['sim_s']-t/20)<1.e-7 and abs(c['wall_s']-c['sim_s']-c['wall_minus_sim_s'])<1.e-9 and
             np.isclose(c['sim_per_wall'],c['sim_s']/c['wall_s'],rtol=1.e-10,atol=0) and 0<c['p50_ms']<=c['p95_ms'],
             'lockstep costs inconsistent')


def audit(row,i):
    trial,_,ref,tag = branch(i)
    h = HORIZONS[tag['source']]
    need(set(row)=={'ticket','device','profile','exclusive','packets','inputs','transport','physical','replay','online'}
         and pin(row['ticket'])==pin(tag) and row['device']==DEVICE and row['profile']==PROFILES[tag['source']]
         and row['exclusive'] is True and i in slots(tag['source']),'unexpected receipt or device')
    inputs,packets = row['inputs'],row['packets']
    age.validate(inputs,tag['mode'])
    need(len(packets)==len(range(1,281,h)) and all(map(age.valid,packets)) and
         packets[60//h]==inputs['old_packet'] and packets[120//h]==inputs['sent_packet'] and
         inputs['fresh'][age.TEXT]==sha(trial.prompt.encode()), 'not the registered delivery')
    x = row['physical']
    tc = row['transport']
    need(set(tc)=={'states','prefix','after','block','later','native'} and all(map(age.valid,tc.values())) and
         tc['states']==ref['states'] and tc['prefix']==ref['prefix'] and
         (tc['after']==ref['after'])==(tc['block']==ref['block'] and tc['later']==ref['later']) and
         (tc['after']==ref['after'])==(x['commands_sha256']==ref['original']) and
         (inputs['adapter_changed'] or tc['after']==ref['after']), 'inconsistent trace or response to unchanged input')
    need(pin(x)==row['replay'] and x['endpoint']['language'] is None and x['actuation'] is None and
         x['endpoint']['predicates'][trial.goal] is x['process']['terminal']['goal_maintained'] and
         row['online']['query_ticks']==list(range(1,281,h)), 'incorrect physical proof')
    verify_public_clock(row['online'],h,x['process']['terminal']['strict_first'])
    if tc['after']==ref['after']:
        need(row['replay']==panel.base.p.anchor(tag['original'])['receipt'],'same actions, different physics')


def common(rows,name):
    h = HORIZONS[name]
    for i,row in zip(slots(name),rows,strict=True):
        audit(row,i)
    witnesses = []
    for row in rows:
        data = row['inputs']
        witnesses.append(pin([row['packets'][:120//h],data['previous'],data['fresh'],data['current_packet']]))
    need(len(set(witnesses))==1,'different original observations across channels')
    return witnesses[0]


def pair(both):
    need(set(both)==set(HORIZONS),'incomplete pilot pair')
    common_inputs = {k:common(rows,k) for k,rows in both.items()}
    need(len({row['packets'][0] for rows in both.values() for row in rows})==1,'different first observation')
    return dict(ledger=pin(both),inputs=common_inputs,score=None)


def replay(root,i):
    trial,proof,ref,tag = branch(i)
    name = tag['source']
    path = root/name/tag['key']
    need(i in slots(name) and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not any(k.startswith('ATLAS_') for k in os.environ)
         and read(path/'attempt.json')==tag,'unbound or non-CPU replay')
    save(path/'replay.lock',tag['key'])
    primary = read(path/'primary.json')
    tape,blocks = (np.load(path/f'{k}.npy',allow_pickle=False) for k in ('actions','native'))
    env = admission.handover(trial,path,None,proof)
    try:
        applied,x,details,no = sim.episode(env,trial,280,replay=tape)
    finally:
        env.close()
    intervals = primary['details'].pop('clock')
    need(no is None and applied.tobytes()==tape.tobytes() and pin(details)==pin(primary['details']) and
         pin(x)==pin(primary['physical']) and sha(tape.tobytes())==x['commands_sha256'] and
         pin(details['states'])==x['states_sha256'],'physics or issued commands not reproducible')
    h = HORIZONS[name]
    stream = evidence(tape,blocks,details['states'],ref,h)
    need(stream['native']==primary['wire']['native'],'changed native blocks')
    cost = clock(intervals,primary['online'],h,x['process']['terminal']['strict_first'])
    save(path/'replay.json',dict(ticket=tag,transport=stream,replay=pin(x),online=cost,delivery=pin(primary['wire'])))


def inspect(root,i):
    _,_,_,tag = branch(i)
    path = root/tag['source']/tag['key']
    row = read(path/'receipt.json')
    audit(row,i)
    cert = read(path/'replay.json')
    wire = dict(packets=row['packets'],inputs=row['inputs'],native=row['transport']['native'])
    need(read(path/'attempt.json')==tag and read(path/'replay.lock')==tag['key'] and
         cert==dict(ticket=tag,transport=row['transport'],replay=row['replay'],online=row['online'],delivery=pin(wire)),
         'missing or different verification')
    return row


def issue(root,name,i,client,egl,gpu):
    trial,proof,ref,tag = branch(i)
    hardware(gpu)
    need(tag['source']==name and i in slots(name) and runner.exclusive(client,gpu),'misrouted or busy')
    path = root/name/tag['key']
    path.mkdir()
    save(path/'attempt.json',tag)
    controller = age.ExpiredOnce(client,tag['mode'],trial.prompt)
    need(controller.horizon==HORIZONS[name],'changed native horizon')
    env = admission.handover(trial,path,egl,proof)
    try:
        tape,x,details,online = sim.episode(env,trial,280,client=controller)
    finally:
        env.close()
        del env
        gc.collect()
    wire = controller.finish(tape)
    blocks = np.stack(controller.chunks)
    for k,v in [('actions',tape),('native',blocks)]:
        with (path/f'{k}.npy').open('xb') as out:
            np.save(out,v,allow_pickle=False)
    save(path/'primary.json',dict(physical=x,details=details,wire=wire,online=online))
    evidence(tape,blocks,details['states'],ref,controller.horizon)
    cpu = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and k!='MUJOCO_EGL_DEVICE_ID'}
    cpu['CUDA_VISIBLE_DEVICES'] = ''
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(i)],
                   check=True,env=cpu,timeout=240)
    verified = read(path/'replay.json')
    need(verified.pop('delivery')==pin(wire),'input changed after verification')
    hardware(gpu)
    row = dict(**verified,device=DEVICE,profile=PROFILES[name],exclusive=runner.exclusive(client,gpu),
               packets=wire['packets'],inputs=wire['inputs'],physical=x)
    save(path/'receipt.json',row)
    need(inspect(root,i)==row,'archived evidence changed')
    print('verified',i,row['replay'],flush=True)
    return row


def run(args):
    root = args.run.resolve()
    name = args.policy
    ids = authorize(root,name,args.release)
    hardware(args.gpu)
    folder = root/name
    folder.mkdir(parents=True)
    save(folder/'assigned.json',dict(grant=args.release,slots=ids,plan=PLAN))
    need(configure(folder)==prior()['stack'] and verify_assets()==124,'simulation layer mismatch')
    entry,verify = (tbd.gate.NATIVE.entry,tbd.profile) if name=='tbd' else (gate.ENTRY,gate.profile)
    with exclusive_device(args.gpu) as egl, sim.policy_worker(entry,args.worker_python,args.dependencies) as client:
        response = verify(client,args.gpu)
        need(pin(response)==PROFILES[name] and runner.exclusive(client,args.gpu),'synthetic response drift')
        save(folder/'synthetic.json',response)
        rows = [issue(root,name,i,client,egl,args.gpu) for i in ids]
        common(rows,name)
        need(runner.exclusive(client,args.gpu),'device changed')
    save(folder/'receipts.json',rows)
    save(folder/'complete.json',pin(rows))
    print('sealed',name,pin(rows),flush=True)


if __name__=='__main__':
    command = argparse.ArgumentParser(description=__doc__)
    target = command.add_mutually_exclusive_group(required=True)
    target.add_argument('--run',type=Path)
    target.add_argument('--replay',type=Path)
    command.add_argument('--slot',type=int)
    command.add_argument('--release')
    command.add_argument('--policy',choices=tuple(HORIZONS))
    command.add_argument('--gpu',type=int)
    command.add_argument('--worker-python',type=Path)
    command.add_argument('--dependencies')
    args = command.parse_args()
    if args.replay:
        replay(args.replay.resolve(strict=True),args.slot)
    else:
        run(args)
