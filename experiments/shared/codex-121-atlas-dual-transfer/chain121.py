"""Continue the verified reference layer one shard at a time. No retry, cleanup or GPU search."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

from layer121 import REFERENCE, RESPONSE, reference
from run121 import HERE, SHARDS, encode, need, read, read_receipt, sha, slots

PILOT = 'cd6123ab872a4a6a57baf3a8b7344461c27218b15e3084b472a3389d11c13a86'


def verify_partition(plan,proof,root,shard):
    docs = []
    for i in slots(proof,shard):
        key = plan['jobs'][i]['key']
        folder = root/key
        need(read(folder/'attempt.json')==dict(slot=i,key=key,admission=REFERENCE,profile=RESPONSE),
             'wrong assigned key or layer')
        doc = read_receipt(plan,proof,i,read(folder/'receipt.json'),RESPONSE)
        need(doc['exclusive_at_end'] and read(folder/'replay.json')==dict(key=key,digest=doc['result']['replay']),
             'shared device or missing replay confirmation; inspect before continuing')
        docs.append(doc)
    digest = sha(encode(docs))
    need(shard!=-1 or digest==PILOT,'unapproved pilot')
    return digest


def ready(plan,proof,root,next_shard):
    need(type(next_shard) is int and 0<=next_shard<=SHARDS,'unknown partition')
    expected = {plan['jobs'][i]['key'] for k in range(-1,next_shard) for i in slots(proof,k)}
    for filename in ('attempt.json','receipt.json','replay.json'):
        need({p.parent.name for p in root.glob('*/'+filename)}==expected,'unresolved or unexpected work')
    for job in plan['jobs']:
        if job['key'] not in expected:
            need(not (root/job['key']).exists(),'unexpected reservation')
    return [verify_partition(plan,proof,root,k) for k in range(-1,next_shard)]


def run(a):
    root = a.run.resolve(strict=True)
    plan,proof = reference()
    seen = ready(plan,proof,root,a.start)
    print('CONFIRMED',seen,flush=True)
    if a.check_only:
        return
    need(a.gpu is not None and a.gpu>=0 and a.worker_python and a.dependencies,'supply an authorized device and worker')
    for k in range(a.start,SHARDS):
        # The child acquires the device lock and verifies idle state before creating a job.
        subprocess.run([sys.executable,'-B','-u',str(HERE/'run121.py'),'--run',str(root),'--shard',str(k),
                        '--attempt','0','--pin',RESPONSE,'--pilot',PILOT,'--gpu',str(a.gpu),
                        '--worker-python',a.worker_python,'--dependencies',a.dependencies],check=True)
        after = ready(plan,proof,root,k+1)
        need(after[:-1]==seen,'previous receipts changed while running another shard')
        seen = after
        print('VERIFIED PARTITION',k,seen[-1],flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--start',type=int,required=True,choices=range(SHARDS+1))
    p.add_argument('--check-only',action='store_true')
    p.add_argument('--worker-python')
    p.add_argument('--dependencies')
    p.add_argument('--gpu',type=int)
    run(p.parse_args())
