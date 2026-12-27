"""Rebuild Tree-40 from assets, without archived sensor files or command tapes.

Trusted evaluator only. Each run is exclusive; a partially used root is not a
resume point. No model, GPU, rendering service or credential is needed.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'
BANK = SHARED/'codex-135-rua-physical-action-tree'
sys.path.insert(0,str(BANK))
import physics135 as runner
from physics135 import encode, live, need, room, sensor, sha, skill
import gate129 as capture

PROTOCOL = 'rua-clean-rebuild-139-v1'
LEDGER = '7f4ecbf9d6d5e36b840647549bc64da3e8b1a2b2cd4809a1a68311d0860831d1'
PILOT = 'e9860f435f323136d5fb83cf502b9826631e0f09adeca9d090c644e324e25603'


@lru_cache(maxsize=1)
def reference():
    jobs = skill.read(BANK/'freeze.json',runner.ROSTER)['jobs']
    raw = gzip.decompress((BANK/'leaves.json.gz').read_bytes())
    need(sha(raw)==LEDGER,'unexpected public reference')
    leaves = json.loads(raw)
    need(len(jobs)==len(leaves)==80 and sha(encode(leaves[:4]))==PILOT,'wrong pilot or denominator')
    for i,(job,leaf) in enumerate(zip(jobs,leaves,strict=True)):
        need(job['init']==i//16 and leaf['physical']['key']==job['key'],'mismatched group')
    return jobs,leaves


def check_rgb(raw,pins):
    size = 256*256*3
    need(len(raw)==2*size and [sha(raw[:size]),sha(raw[size:])]==pins,'unmatched camera bytes')


def digest(root,i):
    jobs,leaves = reference()
    j,expected = jobs[i],leaves[i]
    folder = root/f'tree{i//4}'/j['key']
    need(skill.read(folder/'lock.json')==j and skill.raw(folder/'receipt.json')==encode(expected)+b'\n',
         f'branch {i}: receipt does not reproduce')
    need(skill.read(folder/'replay.json')==expected['replay'] and
         skill.read(folder/'primary.json')=={k:expected[k] for k in ('physical','views')},'missing independent replay')
    requests = np.load(folder/'requests.npy',allow_pickle=False)
    need(requests.shape==(280,7) and requests.dtype==np.float32 and
         runner.command_hash(requests)==expected['physical']['common']['requested'],'rebuilt requests changed')
    for tick,v in zip(live.TICKS,expected['views'],strict=True):
        check_rgb((folder/f'{tick}.rgb').read_bytes(),v['rgb'])
    return sha(encode(expected))


def locate(root,i):
    # The old 129 recognizer and 130 forced episodes are not run. The two
    # captures check goal invariance, not two draws of the same experience.
    folder = root/f'layout{i}'
    folder.mkdir()
    need(skill.configure(folder)==skill.prior()['stack'],'simulator stack changed')
    sensor.software_device()
    axis = skill.jaw.verify_robot()
    pair = skill.admission.measure_cpu(skill.SCENE,i,folder/'reset')
    need(encode(pair)==encode(room.PROOF['cpu'][i]),'reset changed')
    views = folder/str(i)
    original = capture.capture(views,skill.trial(i,'ap'),room.PROOF,store=True)
    other = capture.capture(views/'opposite',skill.trial(i,'br'),room.PROOF,store=False)
    need(original==other==room.PROOF['estimates'][i]['views'],'observation or calibration changed')
    measured = skill.sense(folder,folder,i,axis)
    need({k:v for k,v in measured.items() if k!='tool_ns'}==
         {k:v for k,v in room.ESTIMATES[i].items() if k!='tool_ns'} and measured['missing'] is None,
         'fresh stereo result differs')
    skill.save(folder/'reset.json',pair)
    print('verified fresh layout',i,flush=True)


def check_layout(root,i):
    folder = root/f'layout{i}'
    m = skill.read(folder/f'measurement-{i}.json')
    need(type(m['tool_ns']) is int and m['tool_ns']>0 and m=={**room.ESTIMATES[i],'tool_ns':m['tool_ns']}
         and sha(encode(skill.read(folder/f'vision{i}.json')))==m['prediction'] and
         encode(skill.read(folder/'reset.json'))==encode(room.PROOF['cpu'][i]),'layout verification failed')
    # Re-read the stored visual and calibration fields using the original protocol.
    skill.v.payload(folder,room.PROOF['estimates'][i])
    return m


def group(root,g):
    folder = root/f'layout{g//4}'
    check_layout(root,g//4)
    flag = '--transfer' if g>=4 else '--dev'
    # No --skill, --live, --fork or --changed directories enter this process.
    subprocess.run([sys.executable,'-B',str(BANK/'physics135.py'),str(root/f'tree{g}'),
                    '--rebuild',str(g),flag,str(folder)],check=True,timeout=400)
    rows = [digest(root,i) for i in range(g*4,g*4+4)]
    skill.save(root/f'group{g}.json',rows)
    print('verified fresh group',g,flush=True)


def audit(root,full):
    groups = 20 if full else 1
    estimates = [check_layout(root,i) for i in range(5 if full else 1)]
    hashes = []
    for g in range(groups):
        batch = [digest(root,i) for i in range(g*4,g*4+4)]
        need(batch==skill.read(root/f'group{g}.json'),'changed branch record')
        hashes.extend(batch)
    return dict(protocol=PROTOCOL,reference=LEDGER,pilot=PILOT,estimates=estimates,receipts=hashes)


def pilot(root):
    root.mkdir(parents=True)
    locate(root,0)
    group(root,0)
    result = audit(root,False)
    skill.save(root/'pilot.json',result)
    print('PILOT',sha(encode(result)+b'\n'))


def finish(root,pin,workers):
    need(pin and 1<=workers<=4,'pilot digest and 1-4 workers required')
    need(set(p.name for p in root.iterdir())=={'layout0','tree0','pilot.json','group0.json'},
         'expected exactly a completed pilot; no retries')
    need(audit(root,False)==skill.read(root/'pilot.json',pin),'unverified pilot')
    skill.save(root/'dispatch.json',dict(pilot=pin,workers=workers))
    for i in range(1,5):
        locate(root,i)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for start in range(1,20,workers):
            batch = range(start,min(start+workers,20))
            list(pool.map(lambda g:group(root,g),batch))
    result = audit(root,True)
    skill.save(root/'complete.json',result)
    print('COMPLETE',sha(encode(result)+b'\n'))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='stage',required=True)
    for name in ('pilot','finish','verify'):
        p = sub.add_parser(name)
        p.add_argument('root',type=Path)
        if name=='finish':
            p.add_argument('--pin',required=True,help='SHA-256 of pilot.json including LF')
            p.add_argument('--workers',type=int,choices=range(1,5),default=1)
    args = ap.parse_args()
    root = args.root.resolve()
    reference()
    if args.stage=='verify':
        need(audit(root,True)==skill.read(root/'complete.json'),'unverified root')
        print('VERIFIED: 5 layouts, 80 leaves, 320 RGB observations including repeats')
        return
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','explicitly hide CUDA')
    skill.verify_files(True)
    if args.stage=='pilot':
        pilot(root)
    else:
        finish(root,args.pin,args.workers)


if __name__=='__main__':
    main()
