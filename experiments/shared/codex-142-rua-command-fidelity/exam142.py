"""CPU-only closed-loop OSC precision control with an action-only replay in another process."""
from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_rebuild as b
from vla_diag_rua_rebuild import runner as sim, room, live, skill, encode, need, sha
from vla_diag_rua_command_codec import SCALES, residual, transport
from physics135 import Hybrid, control, pc, command_hash

VERSION = 'rua-osc-fidelity-142-v1'


def label(index,mode):
    job = b.reference()[0][index]
    return dict(index=index,mode=mode,key=sha(encode([VERSION,b.LEDGER,job['key'],mode,SCALES[mode]])))


def expected_grants(direct):
    return [dict(start=a,limit=b,end=b,reason='completed',remaining=280-b,returned=True,can_act=b<280)
            for a,b in [(0,140),(140,240),(260 if direct else 240,280)]]


def project(job,p,openings):
    u = p['common']
    entry = p['outcomes'][job['route']]
    return dict(requested=u['requested'],applied=u['commands'],states=u['states'],prefixes=u['prefixes'],
                changed=u['changed'],grip_blocks=u['grip_blocks'],process=entry['process'],
                mask=entry['target_mask'],held=u['held'],openings=openings)


def original(i):
    jobs,leaves = b.reference()
    row = leaves[i]
    return project(jobs[i],row['physical'],[v['opening'] for v in row['views']])


def closed(job,env,plans,mode):
    obs = env.env._get_observations()
    requested,sent,executed,states,openings = [],[],[],[],[]
    goal = job['route']
    meter = pc.TransferRecorder(env,skill.SCENE.id,goal,pc.N)
    obj = live.bank.inst(skill.SCENE.assignments(goal)[0][0])

    def opening():
        fingers = obs['robot0_gripper_qpos']
        openings.append(float(np.clip((fingers[0]-fingers[1])/.08,0.,1.)))

    def step(u):
        nonlocal obs
        x = transport(u,mode)
        y = live.actuate(x,len(states)+1,job['fault'])
        requested.append(u.copy())
        sent.append(x.copy())
        executed.append(y.copy())
        obs,_,_,_ = env.env.step(y.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        meter.tick(y[-1])
        return obs

    opening()
    host = Hybrid('fixed skill route',obs,step,budget=pc.N)
    history = job['tools']+[job['suffix']]
    direct = job['suffix']=='RETRY'
    for stage,end in enumerate(live.TICKS[1:]):
        if stage==2 and direct:
            control.takeover(host,list(control.OPEN))
        with host.delegate(end-host.tick,frame=host.tick) as lease:
            def write(u):
                host.submit([u.tolist()],frame=host.tick,lease=lease)
                return obs
            targets = live.segment(plans,history[:stage+1],[],meter.gripper[-1] if stage else -1)
            if stage==2 and direct:
                targets = targets[1:]
            servo = pc.Exam('fixed motion',obs,write,budget=pc.N,rgb=False)
            asyncio.run(live.execute(servo,targets,0,[]))
        need(host.tick==end and host.events[-1]['returned'],'lost hand-back')
        opening()
    need(len(states)==host.tick==280 and host.owner=='closed' and host.events==expected_grants(direct),'bad grants')
    raw,wire,applied = map(np.stack,(requested,sent,executed))
    stats = residual(raw,wire,mode)
    proc = meter.finish()
    need(proc.pop('clock')['full']['complete_calls']==0,'unrequested inference')
    p = dict(requested=command_hash(wire),applied=command_hash(applied),states=sha(encode(states)),
             prefixes={str(n):[command_hash(applied[:n]),sha(encode(states[:n]))] for n in (140,220,240)},
             changed=(np.flatnonzero(np.any(applied!=wire,axis=1))+1).tolist(),
             grip_blocks=[int(x[-1]) for x in applied[19::20]],process=proc,
             mask=meter.fingers[239].get(obj,0),held=sorted(k for k,v in meter.fingers[239].items() if v==3),
             openings=openings)
    return dict(servo=command_hash(raw),residual=stats,grants=host.events,physical=p),raw,wire


def validate(index,mode,row):
    job = b.reference()[0][index]
    need(set(row)=={'label','servo','residual','grants','physical','replay'} and row['label']==label(index,mode),
         'foreign execution')
    p,err,ref = row['physical'],row['residual'],original(index)
    need(row['replay']==sha(encode(p)) and set(p)==set(ref) and p['process']['terminal']['horizon']==280 and
         p['changed']==ref['changed'] and p['grip_blocks']==ref['grip_blocks'] and
         row['grants']==expected_grants(job['suffix']=='RETRY') and p['openings'][0]==ref['openings'][0]
         and len(p['openings'])==4 and all(0<=x<=1 for x in p['openings']),'physical budget or hand-back drift')
    target = live.bank.inst(skill.SCENE.assignments(job['route'])[0][0])
    need(p['mask'] in (0,1,2,3) and (p['mask']==3)==(target in p['held']) and
         (p['applied']!=p['requested'])==job['fault'],'changed gripper or trigger')
    if mode=='f32':
        need(encode(p)==encode(ref) and row['servo']==p['requested'] and err==dict(changed_ticks=0,first=None,
             changed_values=0,max_abs=0.,squared=0.),'continuous calibration failed')
    else:
        need(0<err['changed_ticks']<=280 and 1<=err['first']<=281-err['changed_ticks'] and
             err['changed_ticks']<=err['changed_values']<=6*err['changed_ticks'] and
             0<err['max_abs']<=.5/SCALES[mode]+1e-7 and
             0<err['squared']<=err['changed_values']*err['max_abs']**2+1e-10 and
             row['servo']!=p['requested'],'no or inconsistent precision exposure')


def check_group(group,mode,rows):
    need(mode in SCALES and group in range(20) and (mode!='f32' or group==0) and len(rows)==4,'unknown group')
    starts = {}
    for index,row in enumerate(rows,4*group):
        validate(index,mode,row)
        job = b.reference()[0][index]
        for tick,v in row['physical']['prefixes'].items():
            key = (tick,job['fault'] if tick=='240' else None)
            need(starts.setdefault(key,v)==v,'future intervention changed the past')
    need(len(starts)==4,'incomplete prefixes')
    return sha(encode(rows)+b'\n')


def run_one(root,i,mode,plans=None,*,replay=False):
    job = b.reference()[0][i]
    t = skill.trial(job['init'],job['route'])
    path = root/str(i)
    pin = label(i,mode)
    if replay:
        need(skill.read(path/'lock.json')==pin and not (path/'replay.json').exists(),'unregistered replay')
    else:
        path.mkdir()
        live.save(path/'lock.json',pin)
        skill.admission.task_file(t.scene,t.init,t.goal,path)
    env = pc.smoke.handover_from(t,path,None,room.PROOF)
    try:
        if replay:
            primary = skill.read(path/'primary.json')
            raw = np.load(path/'servo.npy',allow_pickle=False)
            tape = np.load(path/'wire.npy',allow_pickle=False)
            need(command_hash(raw)==primary['servo'] and residual(raw,tape,mode)==primary['residual'],'codec drift')
            p,openings,_ = sim.simulate(job,env,path,tape)
            verified = project(job,p,openings)
            need(encode(verified)==encode(primary['physical']),'state, physical or process mismatch')
            if mode=='f32':
                need(encode(p)==encode(b.reference()[1][i]['physical']),'continuous replay changed original judgments')
        else:
            primary,raw,tape = closed(job,env,plans,mode)
    finally:
        env.close()
    if replay:
        live.save(path/'replay.json',sha(encode(verified)))
        return
    live.save(path/'primary.json',primary)
    for name,data in [('servo',raw),('wire',tape)]:
        with (path/(name+'.npy')).open('xb') as f:
            np.save(f,data,allow_pickle=False)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),mode,'--replay',str(i)],
                   check=True,timeout=180)
    row = dict(label=pin,**primary,replay=skill.read(path/'replay.json'))
    validate(i,mode,row)
    live.save(path/'receipt.json',row)
    print('verified',mode,i,flush=True)
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('mode',choices=tuple(SCALES))
    m = ap.add_mutually_exclusive_group(required=True)
    m.add_argument('--group',type=int,choices=range(20))
    m.add_argument('--replay',type=int,choices=range(80))
    ap.add_argument('--bank',type=Path,help='verified clean 139 root for the five stereo predictions only')
    ap.add_argument('--calibration')
    ap.add_argument('--pilot')
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','hide CUDA')
    mode,g = args.mode,args.group
    if args.replay is not None:
        return run_one(args.root,args.replay,mode,replay=True)
    root = args.root.resolve()
    need(args.bank and (mode!='f32' or g==0),'unapproved group')
    if mode!='f32':
        need(args.calibration and check_group(0,'f32',skill.read(root/'f32-0'/'group.json'))==args.calibration,
             'missing continuous control')
    if g:
        need(args.pilot and check_group(0,mode,skill.read(root/f'{mode}-0'/'group.json'))==args.pilot,
             'unverified precision pilot')
    skill.verify_files(True)
    skill.jaw.verify_robot()
    i = g//4
    source = args.bank.resolve()
    need(b.check_layout(source,i)==skill.read(source/'complete.json')['estimates'][i],'unknown stereo inputs')
    plans = live.programs(source/f'layout{i}'/f'vision{i}.json',room.ESTIMATES[i]['prediction'])
    target = root/f'{mode}-{g}'
    target.mkdir(parents=True)
    need(skill.configure(target)==skill.prior()['stack'],'unexpected runtime')
    rows = [run_one(target,i,mode,plans) for i in range(4*g,4*g+4)]
    digest = check_group(g,mode,rows)
    live.save(target/'group.json',rows)
    print('GROUP',mode,g,digest,flush=True)


if __name__=='__main__':
    main()
