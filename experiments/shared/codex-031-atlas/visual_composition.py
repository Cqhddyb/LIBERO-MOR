"""AT09i: concatenate two frozen visual tools on one continuous physics clock."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

from bank_audit import HERE, bank, encode, need, sha
from native_reset import BRANCHES, configure, save
from reset_census import prior
import jaw_controls as jaw
import pose_controls as pc
import robot_witness as witness
import visual_controls as visual

PROTOCOL = 'AT09i-visual-composition-v1'
SOURCE = '8ac8da9c63c80cd0e9451475ad6a5aa15381a11508d6b880a4375cae80c309fa'
SCENE = pc.smoke.SCENE
PLAN = [(i,g) for i in range(5) for g in BRANCHES]


def previous():
    raw = (HERE/'jaw_controls.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==SOURCE,'wrong tools')
    doc = json.loads(raw)
    need(encode(jaw.report(doc['estimates'],doc['rows']))+b'\n'==raw,'prior drift')
    need(doc['summary']['all']['discriminating']==10,'one-object controls not ready')
    return doc


def key(i,goal):
    need((i,goal) in PLAN,'unsupported assignment')
    meta = SCENE.compile(i,goal)[0]
    return sha(encode([meta['request_id'],meta['bddl_sha256'],SOURCE,pc.VERSION,'A then B',witness.STEPS]))


def programs(prediction,goal):
    need(goal in BRANCHES,'require two opposite destinations')
    return [visual.targets(prediction,atom) for atom in goal.split('-')]


def episode(env,goal,*,plans=None,replay=None):
    need((plans is None)!=(replay is None),'choose visual control or replay')
    rec = pc.TransferRecorder(env,SCENE.id,goal,witness.STEPS)
    raw = env.env._get_observations()
    actions,states,codes = [],[],[]
    def step(cmd):
        nonlocal raw
        need(cmd.shape==(7,) and cmd.dtype==np.float32 and np.isfinite(cmd).all() and abs(cmd).max()<=1,'invalid action')
        actions.append(cmd.copy())
        raw,_,_,_ = env.env.step(cmd.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(cmd[-1])
        if len(actions)>witness.STEPS-10:
            codes.append(pc.atom_codes(env,rec,SCENE))
        return raw
    if plans is not None:
        need(len(plans)==2,'two visual programs required')
        for plan in plans:
            api = pc.Exam('visual tool',raw,step,budget=pc.N,rgb=False)
            need(len(asyncio.run(pc.execute(api,plan)))==14,'visual receipt mismatch')
    else:
        need(replay.shape==(witness.STEPS,7),'truncated playback')
        for cmd in replay: step(cmd)
    proc = rec.finish()
    full = proc.pop('clock')['full']
    need(abs(full['sim_s']-28)<1.e-6 and full['complete_calls']==0,'clock mismatch')
    array = np.array(actions,dtype='<f4')
    need(array.shape==(witness.STEPS,7) and np.array_equal(array[:,-1],([-1]*80+[1]*140+[-1]*60)*2),'control schedule')
    t = proc['terminal']
    result = dict(commands=sha(array.tobytes()),states=sha(encode(states)),process=sha(encode(proc)),
                  window=pc.terminal_readout(codes,None)['window'],contact=bool(t['terminal_contact_steps']),
                  events=[witness.event(rec,bank.inst(obj),i) for i,obj in enumerate((SCENE.a,SCENE.b))],
                  strict=t['strict'],strict20=t['strict20'],tolerant=proc['quality']['tolerant'],other_run3=t['other_run3'])
    witness.score(goal,result)
    def prefix(k): return [sha(array[:k].tobytes()),sha(encode(states[:k]))]
    return dict(physical=result,pick=prefix(pc.PREFIX),first=prefix(pc.N)),array


def run_one(root,k,*,plans=None):
    i,g = PLAN[k]
    ident = key(i,g)
    folder = root/ident
    if plans is not None:
        folder.mkdir()
        save(folder/'lock.json',dict(key=ident,index=k))
        with (folder/'episode.bddl').open('xb') as stream: stream.write(SCENE.compile(i,g)[1].encode())
        replay = None
    else:
        save(folder/'replay.lock',ident)
        replay = np.load(folder/'actions.npy',allow_pickle=False)
    env = pc.smoke.handover(pc.request(i,g),folder,None)
    try:
        data,actions = episode(env,g,plans=plans,replay=replay)
    finally:
        env.close()
    if replay is not None:
        need(encode(data)+b'\n'==(folder/'primary.json').read_bytes(),'different replay')
        save(folder/'replay.json',sha(encode(data)))
        return
    with (folder/'actions.npy').open('xb') as stream: np.save(stream,actions,allow_pickle=False)
    save(folder/'primary.json',data)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--replay',str(root),'--index',str(k)],
                   check=True,timeout=150)
    pin = json.loads((folder/'replay.json').read_bytes())
    need(pin==sha(encode(data)),'bad playback pin')
    row = dict(key=ident,init=i,goal=g,data=data,replay=pin)
    save(folder/'receipt.json',row)
    print('VERIFIED',k,flush=True)
    return row


def report(rows):
    prior_rows = previous()['rows']
    singles = {(r['init'],r['goal']):r['physical'] for r in prior_rows}
    need(len(rows)==len({r['key'] for r in rows})==10,'incomplete visual controls')
    metrics = []
    for (i,g),row in zip(PLAN,rows,strict=True):
        data = row['data']
        need(set(row)=={'key','init','goal','data','replay'} and (row['init'],row['goal'])==(i,g)
             and row['key']==key(i,g) and row['replay']==sha(encode(data)), 'unbound result')
        need(set(data)=={'physical','pick','first'} and all(len(data[k])==2 and all(
            re.fullmatch('[a-f0-9]{64}',s) for s in data[k]) for k in ('pick','first')),'prefix')
        atomic = singles[i,g.split('-')[0]]
        scores = witness.score(g,data['physical'])
        scores['first_matches_atomic'] = int(data['first']==[atomic['commands'],atomic['states']])
        metrics.append(scores)
    def group(indices):
        pairs = [i for i in indices if i%2==0]
        same = [rows[i]['data']['pick']==rows[i+1]['data']['pick'] for i in pairs]
        both = sum(ok and metrics[i]['witnessed'] and metrics[i+1]['witnessed'] for ok,i in zip(same,pairs,strict=True))
        return dict(pairs=len(pairs),matched_pick=sum(same),both_witnessed=both,
                    **{k:sum(metrics[i][k] for i in indices) for k in metrics[0]})
    return dict(protocol=PROTOCOL,privileged=False,selection='forced',atomic_receipt=SOURCE,rows=rows,
                summary=dict(all=group(list(range(10))),dev=group([2,3]),other=group([0,1,*range(4,10)]),
                             reused_predictions=5,reused_singles=20,primary_ticks=5600,action_receipts=280,
                             cpu_replays=10,policy_calls=0))


def run(root,source):
    root.mkdir(parents=True)
    need(configure(root)==prior()['stack'],'runtime drift')
    jaw.verify_robot()
    doc = previous()
    ids = [key(*x) for x in PLAN]
    need(len(set(ids))==10 and not set(ids)&{r['key'] for r in doc['rows']}, 'duplicate control')
    save(root/'plan.json',ids)
    rows = []
    for i,entry in enumerate(doc['estimates']):
        pred = json.loads((source/f'vision{i}.json').read_bytes())
        need(sha(encode(pred))==entry['corrected_pin'],'unverified prediction')
        routes = [programs(pred,g) for g in BRANCHES]
        need(routes[0][0][:7]==routes[1][0][:7],'first pick plans differ')
        for plans in routes: rows.append(run_one(root,len(rows),plans=plans))
    result = report(rows)
    save(root/'visual_composition.json',result)
    print(result['summary']['all'])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    for k in ('run','replay','verify'): mode.add_argument('--'+k,type=Path)
    ap.add_argument('--index',type=int,choices=range(10))
    ap.add_argument('--source',type=Path)
    args = ap.parse_args()
    if args.verify:
        raw = args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc = report(json.loads(raw)['rows'])
        need(encode(doc)+b'\n'==raw,'modified summary')
        print(sha(raw),doc['summary'])
    else:
        need(os.environ['CUDA_VISIBLE_DEVICES']=='','CPU only')
        if args.run: run(args.run.resolve(),args.source.resolve(strict=True))
        else: run_one(args.replay,args.index)
