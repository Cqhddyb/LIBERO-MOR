"""Simulation only. Replay a fixed request tape; omit the inverse on the direct jaw channel only."""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_gripper as codec
import vla_diag_rua_rebuild as bank
from vla_diag_rua_rebuild import runner, live, room, skill, sha, encode, need
from physics135 import Hybrid, pc, command_hash, control

VERSION = 'rua-takeover-gripper-negative-v1'
OPEN = np.tile(np.asarray(control.OPEN,dtype='<f4'),(20,1))
ZERO = np.zeros_like(OPEN)


def pin(data):
    return sha(encode(data))


def slots(group):
    need(type(group) is int and 0<=group<20,'unknown group')
    return [4*group+1,4*group+3]


def plan():
    jobs,leaves = bank.reference()
    trials = []
    for g in range(20):
        for i in slots(g):
            j,p = jobs[i],leaves[i]['physical']
            need(j['suffix']=='RETRY' and j['init']==g//4 and j['route']==runner.GOALS[g%4] and
                 j['fault'] is (i%4==3) and p['first_tail']==command_hash(OPEN), 'changed original')
            trials.append(dict(index=i,baseline=pin(leaves[i]),key=pin([VERSION,j['key'],bank.LEDGER]),
                               original=p['common']['requested'],route=j['route'],blocked=j['fault'],layout=g//4))
    need(len({t['key'] for t in trials})==40, 'repeated ticket')
    return dict(schema=VERSION,bank=bank.LEDGER,channel=6,ticks=[241,260],unit='closure',inverse=False,trials=trials)


@lru_cache(None)
def locked():
    data = plan()
    need(encode(data)==encode(skill.read(HERE/'plan.json')), 'plan drift')
    return data,pin(data)


def ticket(i):
    need(type(i) is int and i in range(1,80,2), 'not a takeover')
    doc,marker = locked()
    return dict(roster=marker,**doc['trials'][i//2])


def check_tapes(raw,wire):
    for u in (raw,wire):
        need(type(u) is np.ndarray and u.shape==(280,7) and u.dtype==np.float32 and
             np.isfinite(u).all() and np.abs(u).max()<=1, 'invalid commands')
    need(raw[240:260].tobytes()==OPEN.tobytes() and wire[240:260].tobytes()==ZERO.tobytes() and
         raw[:240].tobytes()==wire[:240].tobytes() and raw[260:].tobytes()==wire[260:].tobytes(),
         'wrong channel, timing or units')


def original(root,i):
    job = bank.reference()[0][i]
    need(bank.digest(root,i)==ticket(i)['baseline'], 'unverified historical controls')
    path = root/f'tree{i//4}'/job['key']/'requests.npy'
    tape = np.load(path,allow_pickle=False)
    need(command_hash(tape)==ticket(i)['original'], 'wrong source tape')
    return tape


def grants():
    return [dict(start=a,limit=b,end=b,reason='completed',remaining=280-b,returned=True,can_act=b<280)
            for a,b in ((0,140),(140,240),(260,280))]


def control_path(j,env,raw):
    """The adapter fault is downstream of valid writer admission, upstream of the release disturbance."""
    obs = env.env._get_observations()
    meter = pc.TransferRecorder(env,skill.SCENE.id,j['route'],pc.N)
    sent,applied,states,codes = [],[],[],[]
    target = live.bank.inst(skill.SCENE.assignments(j['route'])[0][0])

    def step(a):
        t = len(sent)
        direct = 240<=t<260
        need(host.owner==('direct' if direct else 'skill') and a.tobytes()==raw[t].tobytes(),
             'writer or incoming command differs')
        b = a.copy()
        if direct:
            b[6] = codec.convert(float(a[6]),'closure')
        sent.append(b)
        y = live.actuate(b,t+1,j['fault'])
        applied.append(y)
        after,_,_,_ = env.env.step(y.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        meter.tick(y[6])
        if t>=270:
            codes.append(pc.atom_codes(env,meter,skill.SCENE))
        return after

    host = Hybrid('fixed motion',obs,step,budget=280)
    for end in (140,240,280):
        if end==280:
            control.takeover(host,list(control.OPEN))
        with host.delegate(end-host.tick,frame=host.tick) as lease:
            for t in range(host.tick,end,20):
                host.submit(raw[t:t+20].tolist(),frame=t,lease=lease)
        need(host.tick==end and host.events[-1]['returned'],'late return')
    need(host.events==grants() and host.owner=='closed','grant mismatch')
    wire = np.stack(sent)
    check_tapes(raw,wire)
    proc = meter.finish()
    need(proc.pop('clock')['full']['complete_calls']==0, 'unexpected worker')
    measured = dict(requested=command_hash(wire),commands=command_hash(applied),states=pin(states),
                    prefixes={str(n):[command_hash(applied[:n]),pin(states[:n])] for n in (140,220,240)},
                    endpoint=pc.terminal_readout(codes,None),process=proc,mask=meter.fingers[239].get(target,0),
                    block=command_hash(applied[240:260]))
    return dict(grants=host.events,physical=measured),wire


def project(j,p):
    u = p['common']
    item = p['outcomes'][j['route']]
    return dict(requested=u['requested'],commands=u['commands'],states=u['states'],prefixes=u['prefixes'],
                endpoint=u['endpoint'],process=item['process'],mask=item['target_mask'],block=p['first_tail'])


def events(i,p):
    job = bank.reference()[0][i]
    name = job['route']
    end = p['endpoint']
    want = pc.terminal_readout([[int(d) for d in row] for row in zip(*end['window'],strict=True)],None)
    proc = p['process']
    term = proc['terminal']
    contact = term['terminal_contact_steps']
    obj = live.bank.inst(skill.SCENE.assignments(name)[0][0])
    held = p['mask']==3
    strict = end['predicates'][name] and not contact
    coll = proc['collateral']
    minor = coll['contact_ticks']<=2 and all(v['max_mm']<=10+1e-9 and v['max_deg']<=10+1e-9
                                            for v in coll['by_body'].values())
    tolerant = end['predicates'][name] and obj not in contact and minor
    need(encode(end)==encode(want) and term['horizon']==280 and term['goal_maintained'] is end['predicates'][name]
         and strict is term['strict'] and minor is coll['minimal_effect'] and tolerant is proc['quality']['tolerant']
         and (obj not in contact) is proc['targets_released'] and p['mask'] in range(4), 'invalid physical verdict')
    return dict(strict=strict,tolerant=tolerant,supported=end['supported'][name],
                strict_supported=strict and end['supported'][name],other_run3=term['other_run3'],held_at_return=held)


def validate(i,row):
    j = bank.reference()[0][i]
    ref = project(j,bank.reference()[1][i]['physical'])
    need(set(row)=={'ticket','grants','physical','replay'} and encode(row['ticket'])==encode(ticket(i)) and
         encode(row['grants'])==encode(grants()), 'unrecognized trial or hand-back')
    p = row['physical']
    need(set(p)==set(ref) and pin(p)==row['replay'] and p['mask']==ref['mask'] and p['prefixes']==ref['prefixes']
         and p['requested']!=ref['requested'] and p['commands']!=ref['commands'] and p['block']==command_hash(ZERO)
         and (p['requested']!=p['commands'])==j['fault'] and all(type(p[k]) is str and len(p[k])==64
         and all(x in '0123456789abcdef' for x in p[k]) for k in ('commands','requested','states')),
         'changed prefix or missing intervention')
    return events(i,ref),events(i,p)


def check_group(g,rows):
    need(type(rows) is list and len(rows)==2,'complete normal and blocked pair required')
    for i,r in zip(slots(g),rows,strict=True):
        validate(i,r)
    return pin(rows)


def run(root,i,source,*,replay=False):
    key = ticket(i)
    j = bank.reference()[0][i]
    raw = original(source,i)
    path = root/key['key']
    t = skill.trial(j['init'],j['route'])
    if replay:
        need(skill.read(path/'lock.json')==key and not (path/'replay.json').exists(), 'unreserved replay')
        wire = np.load(path/'wire.npy',allow_pickle=False)
        check_tapes(raw,wire)
    else:
        path.mkdir()
        live.save(path/'lock.json',key)
        skill.admission.task_file(t.scene,t.init,t.goal,path)
    env = pc.smoke.handover_from(t,path,None,room.PROOF)
    try:
        if replay:
            actual,_,_ = runner.simulate(j,env,path,wire)
            measured = project(j,actual)
            need(encode(measured)==encode(skill.read(path/'primary.json')['physical']), 'independent replay mismatch')
            live.save(path/'replay.json',pin(measured))
            return
        primary,wire = control_path(j,env,raw)
    finally:
        env.close()
    live.save(path/'primary.json',primary)
    with (path/'wire.npy').open('xb') as stream:
        np.save(stream,wire,allow_pickle=False)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--bank',str(source),
                    '--replay',str(i)],check=True,timeout=180)
    row = dict(ticket=key,**primary,replay=skill.read(path/'replay.json'))
    validate(i,row)
    live.save(path/'receipt.json',row)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--bank',type=Path,required=True)
    parser.add_argument('--pilot')
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument('--replay',type=int)
    option.add_argument('--group',type=int,choices=range(20))
    args = parser.parse_args()
    root,source = args.root.resolve(),args.bank.resolve(strict=True)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not root.is_relative_to(source) and
         not source.is_relative_to(root),'CPU only, use a fresh location')
    if args.replay is not None:
        return run(root,args.replay,source,replay=True)
    g = args.group
    if g:
        need(check_group(0,skill.read(root/'g0'/'group.json'))==args.pilot and
             args.pilot==check_group(0,skill.read(HERE/'pilot.json')), 'unverified pilot')
    else:
        need(args.pilot is None and not root.exists(), 'pilot already attempted')
        root.mkdir()
    target = root/f'g{g}'
    target.mkdir()
    skill.verify_files(True)
    skill.jaw.verify_robot()
    need(skill.configure(target)==skill.prior()['stack'], 'different stack')
    rows = [run(target,i,source) for i in slots(g)]
    digest = check_group(g,rows)
    live.save(target/'group.json',rows)
    print('VERIFIED',g,digest)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        live.save(HERE/'plan.json',plan())
        print(locked()[1])
    else:
        main()
