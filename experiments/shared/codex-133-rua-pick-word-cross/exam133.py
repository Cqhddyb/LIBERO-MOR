"""Cross pickup instruction and receiver on fixed public images. Never consult physical labels."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-131-rua-living-hybrid'))
import card131 as source
from card131 import encode, host, live, need, room, sha, skill, wire, write
import card116

VERSION = 'rua-pick-cross-133-v1'
MODES = ('both','front','wrist','gray')
GRAY = np.full((256,256,3),127,dtype=np.uint8)
PRIOR = '46bb8e5486b527ad978c4ed7126d8236140b555febc7b37d2068bd72e7590fbc'


def identity(rgb,prompt):
    return sha(encode([room.sim.PIN,host.model.sources(),rgb,prompt]))


def stable(query):
    return {**query,'reply':{k:v for k,v in query['reply'].items() if k!='ms'}}


def synthetic(g):
    host.verify_gate(g)
    return sha(encode({f:[stable(c) for c in pair] for f,pair in g['checks'].items()}))


@lru_cache(maxsize=1)
def parents():
    card, records = source.checked_data()
    need(card['ledger']==PRIOR,'unregistered parent')
    gates = json.loads(gzip.decompress((source.HERE/'episodes.json.gz').read_bytes()))['gates']
    responses = {synthetic(g) for g in gates.values()}
    need(len(responses)==1,'unstable inference gate')
    views, old = {},{}
    for index,item in enumerate(records):
        case = room.PLAN[index]
        q = item['queries'][0]
        d = item['row']['online']['decisions'][0]
        start = dict(opening=d['opening'],rgb=d['rgb'])
        need(views.setdefault(case.init,start)==start,'start is not physically matched')
        k = identity(d['rgb'],q['prompt'])
        rows = old.setdefault(k,[])
        need(not rows or stable(q)==stable(rows[0][1]),'nonrepeatable pickup')
        rows.append((index,q))
    need(len(views)==5 and len(old)==10 and all(len(v)==4 for v in old.values()), 'old multiplicities')
    # Other real 8B pickup panels use different public images. Guard against overlap.
    other = set()
    prior = host.old.parent
    for part in prior.PANELS:
        doc = json.loads(gzip.decompress((prior.HERE/(part+'.json.gz')).read_bytes()))
        for item in doc['records']:
            d = item['row']['online']['decisions'][0]
            other.add(identity(d['rgb'],item['queries'][0]['prompt']))
    _, items = card116.checked_data()
    for item in items:
        d = item['row']['online']['decisions'][0]
        other.add(identity(d['rgb'],item['queries'][0]['prompt']))
    return views,old,other,responses.pop()


def images(root,i):
    views = parents()[0][i]
    if (root/f'{i}.bin').exists():
        raw = (root/f'{i}.bin').read_bytes()
        k,_,rgb = wire.unpack(raw)
        expected = room.PLAN[8*i].meta([],views['opening'])
        need(k==0 and wire.pack(expected,rgb)==raw,'incorrect original instruction')
    else:
        pairs = []
        for camera in live.sensor.CAMERAS:
            with np.load(root/str(i)/(camera+'.npz'),allow_pickle=False) as arrays:
                pairs.append(arrays['color'])
        rgb = np.stack(pairs)
    need(live.rgb_pins(rgb)==views['rgb'],'incorrect sensor evidence')
    return rgb


def meta(i,item,dest):
    return dict(stage=0,history=[],opening=parents()[0][i]['opening'],update=None,
                instruction=wire.ORDERS[2*item+dest])


def roster(root=None,requests=None):
    views,old,other,gate = parents()
    entries,cells,packets = {},[],{}
    gray = sha(GRAY.tobytes())
    for i in range(5):
        if root is not None:
            original = images(root,i)
        for mode in MODES:
            rgb = views[i]['rgb'].copy()
            if root is not None:
                pair = original.copy()
            for j,keep in enumerate(('front','wrist')):
                if mode not in ('both',keep):
                    rgb[j] = gray
                    if root is not None:
                        pair[j] = GRAY
            for item in (0,1):
                for dest in (0,1):
                    m = meta(i,item,dest)
                    prompt = sha(host.model.prompt(m,'alias').encode())
                    key = identity(rgb,prompt)
                    if root is not None:
                        packet = wire.pack(m,pair)
                        need(live.rgb_pins(pair)==rgb and packets.setdefault(key,packet)==packet,'dedup collision')
                        request = sha(packet)
                    else:
                        request = requests[key]
                    need(re.fullmatch('[a-f0-9]{64}',request) and key not in other,'invalid or repeated input')
                    reused = [n for n,_ in old.get(key,[])]
                    if reused:
                        need(mode=='both' and all(q['reply']['query']==request for _,q in old[key]), 'old packet drift')
                    entry = dict(id=key,rgb=rgb,prompt=prompt,query=request,reused=reused)
                    need(entries.setdefault(key,entry)==entry,'inconsistent content identity')
                    cells.append(dict(init=i,item=item,dest=dest,mode=mode,id=key))
    jobs = [k for k,v in entries.items() if not v['reused']]
    need(len(set(v['query'] for v in entries.values()))==len(entries)==64 and len(jobs)==54 and
         set(old).issubset(entries) and len(cells)==80 and
         all(next(c for c in cells if c['id']==k)['init']==0 for k in jobs[:4]), 'question coverage')
    return dict(version=VERSION,parent=PRIOR,synthetic=gate,entries=entries,cells=cells,jobs=jobs),packets


def locked(root=None):
    doc = skill.read(HERE/'inputs.json')
    expected,packets = roster(root,{k:v['query'] for k,v in doc['entries'].items()})
    need(encode(doc)==encode(expected), 'input roster drift')
    return doc,packets


def check_call(doc,key,query):
    entry = doc['entries'][key]
    cell = next(c for c in doc['cells'] if c['id']==key)
    text = host.model.prompt(meta(cell['init'],cell['item'],cell['dest']),'alias')
    host.verify_call(query,0,entry['query'],text,'alias')
    need(query['prompt']==entry['prompt'],'prompt drift')


def load(out,doc):
    need(not list(out.glob('*.pending')), 'unsettled request')
    records,gates = [],{}
    for i,p in enumerate(sorted(out.glob('*.json'))):
        r = skill.read(p)
        need(p.name==f'{i:02d}.json' and r['key']==doc['jobs'][i] and re.fullmatch('[a-f0-9]{64}',r['gate']),
             'noncontiguous or unknown input')
        if r['gate'] not in gates:
            gate = skill.read(out/(r['gate']+'.gate'))
            need(sha(encode(gate))==r['gate'] and synthetic(gate)==doc['synthetic'],'unqualified session')
            gates[r['gate']] = gate
        check_call(doc,r['key'],r['call'])
        records.append(r)
    return dict(version=VERSION,roster=sha(encode(doc)+b'\n'),records=records,gates=gates)


def run(root,out,argv,stop,pilot=None):
    doc,packets = locked(root)
    out.mkdir(parents=True,exist_ok=True)
    records = load(out,doc)['records']
    start = len(records)
    need((start,stop) in ((0,4),(4,len(doc['jobs']))),'pilot first and no retry')
    if start:
        need(sha(encode(records))==pilot,'wrong pilot')
    with host.old.peer(argv,inference=True) as (gate,infer):
        need(synthetic(gate)==doc['synthetic'],'different policy responses')
        pin = sha(encode(gate))
        write(out/(pin+'.gate'),gate)
        for i in range(start,stop):
            key = doc['jobs'][i]
            pending = out/f'{i:02d}.pending'
            write(pending,dict(key=key,gate=pin))
            q = infer(host.model.pack(packets[key],'alias'))
            check_call(doc,key,q)
            write(out/f'{i:02d}.json',dict(key=key,gate=pin,call=q))
            pending.unlink()
            print('verified',i+1,'of',stop,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--prepare',type=Path)
    ap.add_argument('--source',type=Path)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--model',help='trusted argv as JSON')
    ap.add_argument('--stop',type=int,choices=(4,54))
    ap.add_argument('--pilot')
    args = ap.parse_args()
    if args.prepare:
        write(HERE/'inputs.json',roster(args.prepare)[0])
    if args.stop:
        run(args.source,args.out,json.loads(args.model),args.stop,args.pilot)
    else:
        doc,_ = locked(args.source)
        print('roster',sha(encode(doc)+b'\n'),len(doc['cells']),len(doc['entries']),len(doc['jobs']))
