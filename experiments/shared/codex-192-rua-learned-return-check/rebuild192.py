"""Rebuild sensor-only endpoint packets from existing replay-verified commands. No policy."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess

import numpy as np

import plan192 as p
from plan192 import admission, base, encode, locked, need, read, save, sha, task
from gate121 import configure, prior, verify_assets
from vla_diag_atlas_breadth import valid_hash


def exclusive(gpu):
    query = ['nvidia-smi','-i',str(gpu),'--format=csv,noheader,nounits','--query-compute-apps=pid']
    return {int(pid) for pid in subprocess.check_output(query,text=True,timeout=15).split()} <= {os.getpid()}


def reservation(i):
    m = task(i)[2]
    return dict(index=i,plan=locked()[1],key=m['key'],replay=m['receipt'])


def verify(i,doc):
    need(set(doc)=={'ticket','rgb','end','exclusive_at_end'} and doc['exclusive_at_end'] is True and
         encode(doc['ticket'])==encode(reservation(i)) and doc['end']==task(i)[2]['end'] and
         type(doc['rgb']) is list and len(doc['rgb'])==2 and all(map(valid_hash,doc['rgb'])) and
         doc['rgb'][0]!=doc['rgb'][1],'unverified endpoint capture')
    return doc


def images(raw,doc):
    need(len(raw)==2*256*256*3,'incomplete RGB pair')
    views = np.frombuffer(raw,dtype=np.uint8).reshape(2,256,256,3)
    need([sha(x.tobytes()) for x in views]==doc['rgb'] and all(np.std(x)>1 for x in views),'unexpected views')
    return views


def tape(folder,i):
    m = task(i)[2]
    d = folder/m['key']
    need(read(d/'replay.json')==dict(key=m['key'],digest=m['receipt']) and
         read(d/'receipt.json')['result']['replay']==m['receipt'], 'missing original independent replay')
    data = np.load(d/'actions.npy',allow_pickle=False)
    need(data.shape==(280,7) and data.dtype==np.float32 and np.isfinite(data).all() and
         np.max(np.abs(data))<=1 and sha(data.astype('<f4').tobytes())==m['commands'], 'wrong original commands')
    return data


def execute(i,folder,commands,gpu,egl):
    trial,proof,m = task(i)
    need(exclusive(gpu), 'shared device before camera replay')
    path = folder/str(i)
    path.mkdir()
    tag = reservation(i)
    save(path/'ticket.json',tag)
    # `handover` normally expects a new task file in camera mode. Do not touch the source directory.
    env = admission.handover(trial,path,egl,proof)
    try:
        actual,physical,detail,online = base.sim.episode(env,trial,280,replay=commands)
        need(online is None and actual.tobytes()==commands.tobytes() and len(detail['states'])==280 and
             sha(encode(physical))==m['receipt'] and physical['states_sha256']==m['states'] and
             physical['end']==m['end'] and p.verdict(trial.goal,physical)==m['label'], 'changed physical outcome')
        def state():
            return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
        need(state()==m['end'], 'wrong terminal time')
        # One explicit sensor publication per camera at the final tick. Convert bottom-up GL rows to upright RGB.
        rgb = [np.flipud(env.sim.render(width=256,height=256,camera_name=c)).copy() for c in admission.camera.VIEWS]
        need(state()==m['end'] and all(x.shape==(256,256,3) and x.dtype==np.uint8 for x in rgb), 'mutated endpoint')
        with (path/'pair.rgb').open('xb') as f:
            f.write(np.stack(rgb).tobytes())
    finally:
        env.close()
        del env
        gc.collect()
    row = dict(ticket=tag,rgb=[sha(x.tobytes()) for x in rgb],end=m['end'],exclusive_at_end=exclusive(gpu))
    save(path/'receipt.json',row)
    return inspect(folder,i)


def inspect(root,i):
    path = root/str(i)
    doc = verify(i,read(path/'receipt.json'))
    need(encode(read(path/'ticket.json'))==encode(doc['ticket']), 'ticket mismatch')
    images((path/'pair.rgb').read_bytes(),doc)
    return doc


def run(args):
    root = args.root.resolve()
    total = 2*len(locked()[0]['pairs'])
    if args.pilot is None:
        root.mkdir()
        ids,stage = range(2),'pilot'
    else:
        early = [inspect(root,i) for i in range(2)]
        need(sha(encode(early))==args.pilot and early==read(root/'pilot.json'), 'verify first pair')
        ids,stage = range(2,total),'rest'
    sources = {name:getattr(args,name).resolve(strict=True) for name in p.PINS}
    need(all(not (root/str(i)).exists() for i in ids) and
         all(not root.is_relative_to(d) for d in sources.values()), 'conflicting output')
    folder = root/stage
    folder.mkdir()
    need(configure(folder)==prior()['stack'] and verify_assets()==124, 'stack or asset drift')
    commands = {i:tape(sources[task(i)[2]['source']],i) for i in ids}
    with base.sim.exclusive_device(args.gpu) as egl:
        for i in ids:
            row = execute(i,root,commands[i],args.gpu,egl)
            print('VERIFIED',i,sha(encode(row)),flush=True)
    rows = [inspect(root,i) for i in ids]
    save(root/(stage+'.json'),rows)
    print('SEALED',len(rows),sha(encode(rows)),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('root','tbd','molmo'):
        ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--gpu',type=int,required=True)
    ap.add_argument('--pilot')
    run(ap.parse_args())
