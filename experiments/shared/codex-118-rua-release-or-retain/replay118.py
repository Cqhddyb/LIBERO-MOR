"""Regrade committed actuator tapes for a new retention goal. No model or visual rendering."""
from __future__ import annotations

import argparse
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-116-rua-live-takeover'))
from peer116 import command_hash, encode, live, need, pc, sha
from vla_diag_rua_intent import ACTIONS, discriminates, retain

PROTOCOL = 'codex-118-rua-release-or-retain-v1'


def verify(job,item):
    need(item['key']==job['key'] and set(item)=={'key','proof','window'}
         and item['proof']==job['proof'] and item['proof']['target_mask']==3,'source mismatch')
    return dict(release=item['proof']['strict'],retain=retain(item['window']))


def grade(job,env,tape):
    t = pc.request(job['init'],job['goal'])
    target = live.bank.inst(t.scene.assignments(t.goal)[0][0])
    need(tape.shape==(280,7) and tape.dtype==np.float32 and np.isfinite(tape).all() and np.abs(tape).max()<=1 and
         command_hash(tape)==job['proof']['requested'],'request drift')
    rec = pc.TransferRecorder(env,t.scene_id,t.goal,280)
    commands,states,window = [],[],[]
    for tick,requested in enumerate(tape,1):
        applied = live.actuate(requested,tick,True)
        commands.append(applied.copy())
        env.env.step(applied.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(applied[-1])
        if tick==240:
            base = float(rec.d.xipos[rec.bodies[target],2])
        if tick>=271:
            contact = rec.fingers[-1]
            window.append(dict(tick=tick,target_mask=contact.get(target,0),other_finger=bool(set(contact)-{target}),
                               grip=int(applied[-1]),delta_z=float(rec.d.xipos[rec.bodies[target],2])-base))
    proc = rec.finish()
    need(proc.pop('clock')['full']['complete_calls']==0,'unexpected inference')
    proof = dict(requested=command_hash(tape),commands=command_hash(commands),states=sha(encode(states)),
                 target_mask=rec.fingers[239].get(target,0),strict=proc['terminal']['strict'],process=sha(encode(proc)),
                 prefix=[command_hash(commands[:240]),sha(encode(states[:240]))])
    return dict(key=job['key'],proof=proof,window=window)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--live',type=Path,nargs='+',required=True)
    ap.add_argument('--extra',type=Path,required=True)
    ap.add_argument('--stop',type=int,choices=[1,6],required=True)
    args = ap.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    spec = json.loads((HERE/'motions.json').read_bytes())
    root = args.root.resolve()
    if not root.exists():
        need(args.stop==1,'pilot required')
        root.mkdir()
        need(live.configure(root)==live.prior()['stack'],'stack drift')
        live.save(root/'lock.json',sha(encode(spec)))
    else:
        need(json.loads((root/'lock.json').read_bytes())==sha(encode(spec)), 'schedule drift')
        os.environ['LIBERO_CONFIG_PATH']=str(root/'config')
        need(all(version(n)==v for n,v in live.prior()['stack'].items()),'different stack')
    for i,state in enumerate(spec['states'][:args.stop]):
        table = {}
        for action in ACTIONS:
            job = state['jobs'][action]
            folder = root/job['key']
            if folder.exists():
                table[action] = verify(job,json.loads((folder/'receipt.json').read_bytes()))
                continue
            need(i>0 or args.stop==1,'must verify pilot first')
            if job['origin']=='116':
                paths = [d/job['source']/'requested.npy' for d in args.live]
            else:
                need(job['origin']=='117','unexpected source')
                paths = [args.extra/job['source']/'requests.npy']
            path, = [p for p in paths if p.is_file()]
            tape = np.load(path,allow_pickle=False)
            folder.mkdir()
            live.save(folder/'lock.json',job)
            t = pc.request(job['init'],job['goal'])
            with (folder/'episode.bddl').open('xb') as f:
                f.write(t.scene.compile(t.init,t.goal)[1].encode())
            env = pc.smoke.handover(t,folder,None)
            try:
                item = grade(job,env,tape)
            finally:
                env.close()
            table[action] = verify(job,item)
            live.save(folder/'receipt.json',item)
        print('regraded',i+1,'discriminates',discriminates(table),flush=True)


if __name__=='__main__':
    main()
