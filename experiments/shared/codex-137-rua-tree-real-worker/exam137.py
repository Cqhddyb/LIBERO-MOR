"""Two disjoint Tree-40 sessions. Verify the controlled worker's sidecar separately from its JSONL answers."""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re
import sys
import time

import infer137 as model

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_tree as tree
from vla_diag_rua_tree import encode, need, room, sha, skill, wire

ROSTER = '11b4833d5c72b1659d54f4542a75e279e0d5187de96937d34db63ec98c3bedf3'


@lru_cache(maxsize=1)
def bank():
    b = tree.Tree()
    need(b.pin==ROSTER and wire.OPTIONS==model.WORDS and tuple(tree.host.model.LIMITS)==model.LIMITS,
         'changed profile or menu')
    # The historical 2B runs use a different workspace. Check the actual per-stage views.
    table = tree.SHARED/'codex-031-atlas'
    old = {tree.pixel_id(d['rgb']) for name in ('live_agent','layouts_agent')
           for r in skill.read(table/(name+'.json'))['rows'] for d in r['online']['decisions']}
    need(not old.intersection(b.pixels),'overlap with earlier 2B controls')
    return b


def walk(split,request):
    b = bank()
    need(split in ('dev','transfer'),'unknown partition')
    cases = room.PLAN[:8] if split=='dev' else room.PLAN[8:]
    seen = {}
    for c in cases:
        history = []
        for stage in range(4):
            k,text,rgb = b.question(c,history)
            if k not in seen:
                seen[k] = request(stage,k,text,rgb)
            word = seen[k]
            need(word in (*wire.OPTIONS[stage],'INVALID'),'unexpected control')
            history.append(word)
            if word=='INVALID':
                break
    return seen


def check_call(row,stage,k,prompt,packet):
    need(set(row)=={'stage','question','answer','prompt','packet','input_tokens','tokens','local_ns','response'}
         and row['stage']==stage and row['question']==k and row['prompt']==prompt and row['packet']==packet
         and row['answer'] in (*wire.OPTIONS[stage],'INVALID') and re.fullmatch('[a-f0-9]{64}',row['response'])
         and re.fullmatch('[a-f0-9]{64}',packet) and all(type(row[n]) is int and row[n]>0
            for n in ('input_tokens','tokens','local_ns')) and row['tokens']<=model.LIMITS[stage],'unbound model call')


def check_gate(gate):
    checks = gate['checks']
    need(gate==dict(profile=model.profile(),checks=checks) and len(checks)==2,'wrong profile')
    stage,k,text,_ = model.unpack(model.synthetic())
    for r in checks:
        check_call(r,stage,k,sha(text.encode()),sha(model.synthetic()))
    stable = [{k:v for k,v in row.items() if k!='local_ns'} for row in checks]
    need(stable[0]==stable[1],'inconsistent warm controls')
    return sha(encode(stable[0]))


def verify(split,log,images=None):
    need(set(log)=={'split','roster','gate','calls','receipts'} and log['split']==split and log['roster']==ROSTER,
         'unknown model ledger')
    check_gate(log['gate'])
    calls,receipts = log['calls'],log['receipts']
    need(len(calls)==len(receipts),'missing response')
    index = 0
    def lookup(stage,k,text,rgb):
        nonlocal index
        need(index<len(calls),'missing reachable request')
        c,r = calls[index],receipts[index]
        index += 1
        check_call(c,stage,k,sha(text.encode()),r['packet'])
        if images is not None:
            need(c['packet']==sha(tree.payload(text,images[tree.pixel_id(rgb)])[:-1]),'changed request bytes')
        need(r==dict(question=k,answer=c['answer'],packet=c['packet'],wait_ns=r['wait_ns']) and
             type(r['wait_ns']) is int and r['wait_ns']>=c['local_ns'],'meter or reply mismatch')
        return c['answer']
    seen = walk(split,lookup)
    need(index==len(calls)==len(seen),'unrequested answer')
    return seen


def run(out,archive,split,argv,pilot=None):
    b = bank()
    images = tree.read_images(b,archive)
    prior = {}
    if split=='transfer':
        need(pilot is not None,'pilot required')
        source = skill.read(out/'dev.json',pilot)
        prior = verify('dev',source,images)
    else:
        out.mkdir(parents=True,exist_ok=False)
    folder = out/split
    folder.mkdir()
    receipts = []
    def request(stage,k,text,rgb):
        need(k not in prior,'attempted second call for archived question')
        line = tree.payload(text,images[tree.pixel_id(rgb)])
        st,key,visible,_ = model.unpack(line[:-1])
        need(k==key and st==stage and visible==text,'input or grammar drift')
        lock = folder/'pending.json'
        tree.save(lock,dict(question=k))
        start = time.perf_counter_ns()
        reply = exchange(line)
        wait_ns = time.perf_counter_ns()-start
        word = tree.parse_reply(reply,k)
        need(word in (*wire.OPTIONS[stage],'INVALID'),'unparsed reply')
        row = dict(question=k,answer=word,packet=sha(line[:-1]),wait_ns=wait_ns)
        tree.save(folder/f'{len(receipts):03d}.json',row)
        receipts.append(row)
        lock.unlink()
        if len(receipts)%10==0:
            print('answered',len(receipts),'distinct inputs',flush=True)
        return word
    with tree.worker(argv,300) as exchange:
        walk(split,request)
    tree.save(folder/'finished',sha(encode(receipts)))


def seal(out,archive,split):
    root = out/split
    need(not (root/'pending.json').exists(),'unresolved request')
    calls = [json.loads(line) for line in (root/'calls.jsonl').read_bytes().splitlines()]
    receipts = [skill.read(root/f'{i:03d}.json') for i in range(len(calls))]
    need(len(list(root.glob('[0-9]*.json')))==len(calls) and skill.read(root/'finished')==sha(encode(receipts)),
         'unclean or excess dispatches')
    data = dict(split=split,roster=ROSTER,gate=skill.read(root/'gate.json'),calls=calls,receipts=receipts)
    answers = verify(split,data,tree.read_images(bank(),archive))
    if split=='transfer':
        need(check_gate(data['gate'])==check_gate(skill.read(out/'dev.json')['gate']),'synthetic response changed')
    tree.save(out/(split+'.json'),data)
    print(split,len(answers),'verified',sha(encode(data)+b'\n'))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('archive',type=Path)
    ap.add_argument('split',choices=('dev','transfer'))
    ap.add_argument('--pilot')
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--worker',help='trusted argv as JSON')
    mode.add_argument('--seal',action='store_true')
    args = ap.parse_args()
    if args.seal:
        seal(args.out,args.archive,args.split)
    else:
        run(args.out,args.archive,args.split,json.loads(args.worker),args.pilot)
