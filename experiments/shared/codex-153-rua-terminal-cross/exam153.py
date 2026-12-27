"""Offline terminal decisions. Cross-check replies against the isolated model logs as in 138."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import freeze153 as f
from freeze153 import checked, e, encode, need, sha, skill, tree, wire
import infer153 as large

PIN = '88694d954032d24c331a25779c1b61b850776ab7698d125b092b5c3f76db9bb9'


def gate(model,doc):
    expected = e.model.profile() if model=='2b' else large.profile()
    need(model in f.MODELS and doc['profile']==expected and set(doc)=={'profile','checks'},'wrong model profile')
    rows = doc['checks']
    raw = e.model.synthetic()
    stage,k,text,_ = e.model.unpack(raw)
    need(len(rows)==2,'missing synthetic pair')
    for r in rows:
        e.check_call(r,stage,k,sha(text.encode()),sha(raw))
    stable = [{k:v for k,v in r.items() if k!='local_ns'} for r in rows]
    need(stable[0]==stable[1],'unstable synthetic response')
    return sha(encode(stable[0]))


def group(model,part):
    spec = checked()
    need(sha(encode(spec)+b'\n')==PIN and model in f.MODELS and part in ('pilot','rest'),'wrong session')
    return spec[part]


def verify(model,part,log,images=None):
    spec = checked()
    keys = group(model,part)
    need(set(log)=={'model','part','roster','gate','calls','receipts'} and log['model']==model and
         log['part']==part and log['roster']==PIN and len(keys)==len(log['calls'])==len(log['receipts']),
         'incomplete or foreign run')
    stable = gate(model,log['gate'])
    for k,c,r in zip(keys,log['calls'],log['receipts'],strict=True):
        e.check_call(c,3,k,spec['inputs'][k]['prompt'],r['packet'])
        need(r==dict(question=k,answer=c['answer'],packet=c['packet'],wait_ns=r['wait_ns']) and
             type(r['wait_ns']) is int and r['wait_ns']>=c['local_ns'],'wrong timing or response')
        if images is not None:
            need(r['packet']==sha(f.packet(spec,k,images)[:-1]),'unmatched camera packet')
    return stable


def run(out,archive,model,part,argv,pilot=None):
    spec = checked()
    images = tree.read_images(e.bank(),archive)
    if part=='rest':
        need(pilot,'pilot required')
        verify(model,'pilot',skill.read(out/model/'pilot.json',pilot),images)
    else:
        need(pilot is None,'unexpected pin')
    keys = group(model,part)
    folder = out/model/part
    folder.mkdir(parents=True)
    receipts = []
    need(all(f.packet(spec,k,images) for k in keys),'archive')
    with tree.worker(argv,300) as exchange:
        for i,k in enumerate(keys):
            line = f.packet(spec,k,images)
            lock = folder/'pending.json'
            tree.save(lock,dict(question=k))
            start = time.perf_counter_ns()
            raw = exchange(line)
            wait_ns = time.perf_counter_ns()-start
            answer = tree.parse_reply(raw,k)
            need(answer in (*wire.OPTIONS[3],'INVALID'),'unparsed declaration')
            row = dict(question=k,answer=answer,packet=sha(line[:-1]),wait_ns=wait_ns)
            tree.save(folder/f'{i:02d}.json',row)
            receipts.append(row)
            lock.rename(folder/f'{i:03d}.sent')
            if (i+1)%10==0:
                print(model,i+1,'of',len(keys),flush=True)
    tree.save(folder/'finished',sha(encode(receipts)))


def seal(out,archive,model,part):
    root = out/model/part
    need(not (root/'pending.json').exists(),'unresolved input')
    calls = [json.loads(line) for line in (root/'calls.jsonl').read_bytes().splitlines()]
    receipts = [skill.read(root/f'{i:02d}.json') for i in range(len(calls))]
    need([skill.read(root/f'{i:03d}.sent') for i in range(len(calls))]==[dict(question=k) for k in group(model,part)],'changed dispatch')
    need(len(list(root.glob('[0-9]*.json')))==len(calls) and skill.read(root/'finished')==sha(encode(receipts)),
         'unverified session')
    data = dict(model=model,part=part,roster=PIN,gate=skill.read(root/'gate.json'),calls=calls,receipts=receipts)
    stable = verify(model,part,data,tree.read_images(e.bank(),archive))
    if part=='rest':
        need(stable==gate(model,skill.read(out/model/'pilot.json')['gate']),'changed synthetic response')
    tree.save(out/model/(part+'.json'),data)
    print(model,part,len(calls),sha(encode(data)+b'\n'),'gate',stable)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('archive',type=Path)
    ap.add_argument('model',choices=f.MODELS)
    ap.add_argument('part',choices=('pilot','rest'))
    ap.add_argument('--pilot')
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument('--worker',help='trusted argv as JSON')
    action.add_argument('--seal',action='store_true')
    a = ap.parse_args()
    if a.seal:
        seal(a.out,a.archive,a.model,a.part)
    else:
        run(a.out,a.archive,a.model,a.part,json.loads(a.worker),a.pilot)
