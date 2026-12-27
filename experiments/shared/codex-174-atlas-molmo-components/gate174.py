"""Qualify the external MolmoAct2 worker before issuing any physical request."""
import argparse
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT),str(HERE.parent/'codex-121-atlas-dual-transfer')]
from benchmark_plugins import molmoact2 as adapter
from gate121 import base, encode, need, save, sha
from resume110 import exclusive
from vla_diag import contract, encode as packet

ENTRY = ROOT/'benchmark_plugins/molmoact2.py'
ADAPTER = '4c83806b9f3cda513290cced3f5ad08cb8d3c2d79fa1e60618662df9a3985423'
TESTS = ('base','proprio','wrist','language','external')


def identity():
    adapter.check_files()
    need(sha(ENTRY.read_bytes().replace(b'\r\n',b'\n'))==ADAPTER,'unexpected adapter')
    return dict(policy=adapter.INTERFACE['revision'],adapter=ADAPTER,reset_seed=adapter.SEED)


def report(rows):
    spec = contract(adapter.INTERFACE)
    need(len(rows)==2*len(TESTS),'expected two passes')
    for tag,r in zip(TESTS*2,rows,strict=True):
        need(set(r)=={'tag','query','chunk','min','max'} and tag==r['tag'] and
             r['query']==sha(packet(base.gate.inputs(tag),spec)) and re.fullmatch('[a-f0-9]{64}',r['chunk']) and
             all(type(r[k]) is float for k in ('min','max')) and -1<=r['min']<=r['max']<=1,'invalid probe')
    need(encode(rows[:5])==encode(rows[5:]),'non-reproducible response')
    need(all(r['chunk']!=rows[0]['chunk'] for r in rows[1:5]),'unresponsive channel')
    return dict(protocol='atlas-molmo-synthetic-v1',identity=identity(),interface=adapter.INTERFACE,
                runtime=adapter.RUNTIME,precision='bfloat16',native_chunk=10,denoising_steps=10,
                synthetic_calls=len(rows),physical_trials=0,rows=rows)


def profile(client,gpu):
    need(client.info==dict(interface=adapter.INTERFACE,file_sha256=sha(ENTRY.read_bytes())) and
         client.spec==contract(adapter.INTERFACE) and exclusive(client,gpu),'worker handshake or GPU drift')
    rows = []
    for tag in TESTS*2:
        obs = base.gate.inputs(tag)
        client.reset()
        chunk,_ = client.predict(obs)
        need(chunk.shape==(10,7) and chunk.dtype==np.float32 and np.isfinite(chunk).all(),'invalid action')
        rows.append(dict(tag=tag,query=sha(packet(obs,client.spec)),chunk=sha(chunk.astype('<f4').tobytes()),
                         min=float(chunk.min()),max=float(chunk.max())))
    need(exclusive(client,gpu),'shared device')
    return report(rows)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--worker-python',type=Path,required=True)
    p.add_argument('--gpu',type=int,required=True)
    p.add_argument('--dependencies',required=True)
    args = p.parse_args()
    args.run.mkdir()
    save(args.run/'lock.json',identity())
    with base.sim.exclusive_device(args.gpu), base.sim.policy_worker(ENTRY,args.worker_python,args.dependencies) as client:
        doc = profile(client,args.gpu)
    save(args.run/'synthetic.json',doc)
    print('PROFILE',sha(encode(doc)))
