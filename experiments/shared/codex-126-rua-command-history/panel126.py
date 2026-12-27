"""Isolated offline intervention on the displayed historical tool request. No actuation."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-123-rua-visual-switch'))
import exam123 as base
import panel123 as source
from panel123 import encode, need, old, sha
from vla_diag_rua_history import HIDDEN, MOVES, RECEIVERS, TRACKS, route

VERSION = 'atlas-route-history-intervention-v1'


def commands(states):
    originals,_,_ = source.rebuilt.r.source()
    _,native = source.prior.frozen.check()
    logs = []
    for s,t in zip(states,originals,strict=True):
        row = native[s['parent']]
        d = row['online']['decisions']
        cmd = d[1]['reply']
        need(row['key']==s['parent']==t['parent'] and d[2]['reply']['query']==s['query']==t['query'] and
             row['physical']['prefixes']['240']==t['jobs']['direct']['proof']['prefix'] and
             row['online']['receipts'][7:12]==[[i,20,i+20,260-i] for i in range(140,240,20)] and
             not d[1]['reused'] and cmd['choice'] in ('PLATE','BASKET'), 'unverified historical command')
        record = dict(episode=row['key'],start=140,end=240,query=cmd['query'],target=cmd['choice'].lower())
        raw = route(record,episode=t['parent'],start=140,end=240,query=cmd['query'],expected=cmd['choice'].lower())
        need(raw==s['landing'], 'history not aligned on the registered development panel')
        logs.append(record)
    return logs


def text(shown,want,first):
    need(shown in (*RECEIVERS,HIDDEN), 'bad history value')
    initial = source.prompts('visual',want,first)
    notice = (f'\nHistorical tool request, destination: {shown}. '
              'The log can be wrong. A request does not prove where the robot actually moved. '
              'Use the current images to check.')
    return initial.replace(source.INTRO,source.INTRO+notice)


def packet(job,folder):
    states,packets = folder
    rgb = source.view(states[job['index']],packets)
    message = text(job['shown'],job['want'],job['first'])
    data = encode(dict(rgb=rgb,text=message))
    need(sha(data)==job['request'] and sha(message.encode())==job['prompt'] and sha(rgb.encode())==job['query'],
         'unbound packet')
    return data


def panel(packets=None):
    original = base.locked()
    states = original['states']
    logs = commands(states)
    stored = None if packets else json.loads((HERE/'inputs.json').read_bytes())
    existing = {} if stored is None else {(j['index'],j['track'],j['want'],j['first']):j for j in stored['jobs']}
    jobs = []
    for i,s in enumerate(states):
        other, = [k for k,p in enumerate(states) if k!=i and p['group']==s['group']]
        # Offline fault only: substitute the opposite branch's recorded **word**.
        # Never bind that record as a valid command in this session.
        need(logs[other]['target']!=logs[i]['target'] and logs[other]['episode']!=logs[i]['episode'], 'no contrast')
        rgb = source.view(s,packets) if packets else None
        key, = {j['query'] for j in original['jobs'] if j['index']==i}
        for track,want,first in product(TRACKS,RECEIVERS,MOVES):
            src = dict(current=i,crossed=other,hidden=None)[track]
            shown = HIDDEN if src is None else logs[src]['target']
            message = text(shown,want,first)
            if packets:
                need(sha(rgb.encode())==key,'different visual input')
                digest = sha(encode(dict(rgb=rgb,text=message)))
            else:
                digest = existing[i,track,want,first]['request']
            need(type(digest) is str and len(digest)==64 and bytes.fromhex(digest).hex()==digest,'malformed request')
            jobs.append(dict(index=i,track=track,source=src,shown=shown,want=want,first=first,query=key,
                             prompt=sha(message.encode()),request=digest))
    jobs.sort(key=lambda j:j['request'])
    keys = {j['request'] for j in jobs}
    need(len(keys)==len(jobs)==72 and not keys.intersection(j['request'] for j in original['jobs']) and
         sorted(Counter(j['prompt'] for j in jobs).values())==[6]*12 and
         sorted(Counter(j['query'] for j in jobs).values())==[12]*6, 'incomplete or repeated battery')
    doc = dict(protocol=VERSION,base=base.PANEL,logs=logs,states=states,jobs=jobs)
    need(stored is None or encode(doc)==encode(stored),'manifest drift')
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--packets',type=Path)
    p.add_argument('--freeze',action='store_true')
    p.add_argument('--export',type=Path)
    a = p.parse_args()
    if a.freeze:
        need(a.packets is not None,'missing physical inputs')
        old.write(HERE/'inputs.json',panel(a.packets))
    doc = panel()
    if a.export:
        need(a.packets is not None,'missing physical inputs')
        with a.export.open('xb') as out:
            for j in doc['jobs']:
                out.write(packet(j,(doc['states'],a.packets))+b'\n')
    print('history',len(doc['jobs']),sha(encode(doc)+b'\n'))
