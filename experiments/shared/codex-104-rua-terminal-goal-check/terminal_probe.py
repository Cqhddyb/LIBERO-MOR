"""Ask about alternate goals at the same end state, without taking actions or sending labels."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-100-rua-atlas-8b-live'))
import card as online
from feedback import encode, need, sha, wire
from run import run_packets, write

PROTOCOL = 'codex-104-rua-terminal-goal-check-v1'
PARENT = 'f8ed1a3f2a582013eac2cd3d3468e46463a571373ab2252f2ce1d147143cf763'
INPUT_PIN = '29490fc2958bcf87706b7a55e79b76622023504e6e9f0e1381e5224f94c57bf3'
ARMS = {'original':0, 'package':2, 'destination':1}


def edit(meta, arm):
    wire.text(meta)
    need(meta['stage']==3 and arm in ARMS, 'terminal stage only')
    order = wire.ORDERS.index(meta['instruction']) ^ ARMS[arm]
    return dict(meta,instruction=wire.ORDERS[order])


def goal(meta):
    index = wire.ORDERS.index(meta['instruction'])
    return 'ab'[index//2] + 'pr'[(index%2) ^ wire.UPDATES.index(meta['update'])]


def strict(physical, target):
    # Monitored fingers in the terminal window disqualify *every* strict target.
    return physical['endpoint']['predicates'][target] and not physical['process']['terminal']['terminal_contact_steps']


def sources():
    doc = online.build(list(online.PANELS))
    need(sha(encode(doc)+b'\n')==PARENT and json.loads((online.HERE/'card.json').read_bytes())==doc,
         'online source changed')
    entries = []
    for k in online.PANELS:
        raw = (online.HERE/(k+'.json.gz')).read_bytes()
        need(sha(raw)==doc['sources'][k]['online_8b'], 'bad parent receipt')
        entries.extend(json.loads(gzip.decompress(raw))['records'])
    rows, original = [], {}
    for i,item in enumerate(entries):
        row = item['row']
        d = row['online']['decisions'][3]
        meta = online.PLAN[i].meta(online.live.words(row)[:3],d['opening'])
        need(goal(meta)==row['goal'] and strict(row['physical'],goal(meta)) is row['physical']['process']['terminal']['strict'],
             'original physical outcome mismatch')
        facts = dict(index=i,parent=row['key'],replay=row['replay'],init=row['init'],fault=row['fault'],
                     original_query=d['reply']['query'],rgb=d['rgb'],opening=d['opening'],history=meta['history'],
                     switch=row['switch'],arms={})
        for name in ARMS:
            new = edit(meta,name)
            prompt = sha(wire.text(new).encode())
            identity = sha(encode([prompt,d['rgb']]))
            facts['arms'][name] = dict(identity=identity,prompt=prompt,goal=goal(new))
            if name=='original':
                answer = d['reply']['choice']
                need(original.setdefault(identity,answer)==answer and prompt==item['queries'][3]['prompt'],
                     'old answers disagree')
        rows.append((facts, meta, row['physical']))
    need(len(rows)==len({x['parent'] for x,_,_ in rows})==40,'missing trials')
    return rows,original


def prepare(private):
    rows, original = sources()
    packets, public = {}, []
    for desc,meta,_ in rows:
        raw = (private/(desc['original_query']+'.bin')).read_bytes()
        k,_,rgb = wire.unpack(raw)
        need(k==3 and sha(raw)==desc['original_query'] and online.live.rgb_pins(rgb)==desc['rgb'] and
             raw==wire.pack(meta,rgb),'not the original terminal observation')
        for arm,item in desc['arms'].items():
            key = item['identity']
            if key not in original:
                packet = wire.pack(edit(meta,arm),rgb)
                previous = packets.setdefault(key,packet)
                need(wire.unpack(previous)[1]==wire.unpack(packet)[1] and
                     json.loads(previous)['rgb']==json.loads(packet)['rgb'],'conflicting visible inputs')
        public.append(desc)
    return dict(protocol=PROTOCOL,parent=PARENT,rows=public,queries={k:sha(p) for k,p in packets.items()}),packets


def frozen():
    doc = json.loads((HERE/'inputs.json').read_bytes())
    need(sha(encode(doc)+b'\n')==INPUT_PIN and doc['parent']==PARENT and doc['protocol']==PROTOCOL,'input pin')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path)
    choice = ap.add_mutually_exclusive_group()
    choice.add_argument('--freeze',action='store_true')
    choice.add_argument('--run',type=Path)
    ap.add_argument('--launcher',type=Path)
    a = ap.parse_args()
    doc, packets = prepare(a.private)
    print('new requests',len(packets),'pin',sha(encode(doc)+b'\n'),flush=True)
    if a.freeze:
        write(HERE/'inputs.json',doc)
    else:
        need(doc==frozen(),'different inputs')
    if a.run:
        command = json.loads(a.launcher.read_bytes())
        need(type(command) is list and command and all(type(x) is str for x in command),'launcher')
        run_packets(packets,a.run,command,stage=3)
