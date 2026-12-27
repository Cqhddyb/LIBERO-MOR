"""Bind the two layout folds and serve the restricted RGB tool without exposing labels."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_selector as suite
from vla_diag_rua_selector import history, encode, need, sha
from panel126 import source

VERSION = 'atlas-held-demo-layout-v1'
WORKER = HERE/'worker128.py'


def worker_pin():
    return sha(WORKER.read_bytes().replace(b'\r\n',b'\n'))


def expected(spec):
    _,_,cases = source.rebuilt.r.source()
    layouts = [c.init for c in cases]
    need(len(layouts)==6 and Counter(layouts)=={0:4,1:2}, 'unexpected layouts')
    ids = []
    for i,c in enumerate(cases):
        key, = {j['query'] for j in spec['jobs'] if j['index']==i}
        need(c.key==spec['states'][i]['parent']==spec['logs'][i]['episode'], 'unmatched episode')
        ids.append(key)
    need(len(set(ids))==6, 'identical handover views')
    rows = []
    for i,layout in enumerate(layouts):
        examples = [dict(index=k,query=ids[k],command=spec['logs'][k]['target'])
                    for k in range(6) if layouts[k]!=layout]
        examples.sort(key=lambda x:x['query'])
        n = len(examples)//2
        need(n in (1,2) and Counter(e['command'] for e in examples)=={'plate':n,'basket':n},'unbalanced practice')
        rows.append(dict(index=i,layout=layout,query=ids[i],examples=examples))
    return sorted(rows,key=lambda x:x['query'])


def messages(spec,rows,packets):
    images = [source.view(s,packets) for s in spec['states']]
    hashes = [sha(x.encode()) for x in images]
    for row in rows:
        i = row['index']
        examples = row['examples']
        need(hashes[i]==row['query'] and all(e['query']==hashes[e['index']] and e['index']!=i
             for e in examples), 'image drift or practice overlap')
        delivery = dict(rgb=images[i],examples=[dict(rgb=images[e['index']],command=e['command']) for e in examples])
        yield encode(delivery)


def freeze(packets):
    spec = history.locked()
    rows = expected(spec)
    for row,raw in zip(rows,messages(spec,rows,packets),strict=True):
        row['request'] = sha(raw)
    plan = dict(version=VERSION,worker=worker_pin(),panel=history.PANEL,rows=rows)
    with (HERE/'plan.json').open('xb') as out:
        out.write(encode(plan)+b'\n')
    print('plan',sha(encode(plan)+b'\n'),'worker',plan['worker'])


def locked(pin):
    spec = history.locked()
    raw = (HERE/'plan.json').read_bytes().replace(b'\r\n',b'\n')
    doc = json.loads(raw)
    need(raw==encode(doc)+b'\n' and sha(raw)==pin and doc['worker']==worker_pin() and
         doc['panel']==history.PANEL and doc['version']==VERSION,'wrong input or tool pin')
    rows = doc['rows']
    need([{k:v for k,v in row.items() if k!='request'} for row in rows]==expected(spec) and
         len({r['request'] for r in rows})==6,'layout leakage or repeated input')
    return spec,rows


def run(packets,root,pin):
    spec,rows = locked(pin)
    jobs = list(messages(spec,rows,packets))
    need([sha(x) for x in jobs]==[r['request'] for r in rows],'inputs changed since registration')
    root.mkdir()
    for row,raw in zip(rows,jobs,strict=True):
        folder = root/row['request']
        folder.mkdir()
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ,CUDA_VISIBLE_DEVICES='',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
            result = subprocess.run([sys.executable,'-I','-B',str(WORKER)],input=raw,cwd=tmp,
                                    env=env,stdout=subprocess.PIPE,check=True,timeout=30)
        data = json.loads(result.stdout)
        need(result.stdout.replace(b'\r\n',b'\n')==encode(data)+b'\n','worker protocol')
        with (folder/'result.json').open('xb') as f:
            f.write(encode(dict(request=row['request'],worker=worker_pin(),distances=data))+b'\n')
        print('recorded',row['request'],flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--packets',required=True,type=Path)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument('--freeze',action='store_true')
    m.add_argument('--out',type=Path)
    p.add_argument('--plan-sha')
    a = p.parse_args()
    if a.freeze:
        freeze(a.packets)
    else:
        run(a.packets,a.out,a.plan_sha)
