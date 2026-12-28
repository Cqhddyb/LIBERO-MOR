"""Bind trusted live Hybrid archives to an outcome-independent request roster."""
from __future__ import annotations

import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_judge_target as target
from vla_diag_rua_judge_target import require, digest

sys.path.insert(0,str(HERE.parent/'codex-131-rua-living-hybrid'))
import card131
sys.path.insert(0,str(HERE.parent/'codex-176-rua-tray-hybrid'))
import card176
from vla_diag_atlas_session import ATOMS, terminal_readout

SOURCES = {'living':card131,'tray':card176}
LEDGERS = {'living':'46bb8e5486b527ad978c4ed7126d8236140b555febc7b37d2068bd72e7590fbc',
           'tray':'484047cf38f977ec9d2142ec43a8d6538c6e44daad15eba8d182fc265fdadedd'}


def write(path,obj):
    with path.open('xb') as stream:
        stream.write(card131.encode(obj)+b'\n')


def schedule():
    require(ATOMS==('ap','ar','bp','br'),'different source windows')
    panels = {}
    for name,src in SOURCES.items():
        splits = {'development':[], 'transfer':[]}
        for case in src.PLAN:
            require(case.init in range(5) and case.initial==(case.init+case.item)%2, 'unexpected legacy layout')
            initial = 'ab'[case.item]+'pr'[case.initial]
            final = 'ab'[case.item]+'pr'[case.initial ^ case.switch]
            surface = 'living' if src is card131 else case.room
            require(case.goal==final and surface in ('living','kitchen','study'), 'wrong final goal')
            splits['development' if case.init==0 else 'transfer'].append(
                dict(id=case.key,surface=surface,initial=initial,final=final,interrupted=case.fault))
        n = 8 if src is card131 else 16
        require(list(map(len,splits.values()))==[n,4*n] and
                [r['id'] for v in splits.values() for r in v]==[t.key for t in src.PLAN], 'plan order or counts')
        panels[name] = {}
        for split,trials in splits.items():
            plan = dict(panel='225-'+name+'-'+split, horizon=280, atoms=list(ATOMS), trials=trials)
            panels[name][split] = dict(plan=plan,pin=target.freeze(plan))
    return dict(protocol='judge-target-225-v1',sources=LEDGERS,panels=panels)


def frozen():
    doc = target.read(HERE/'plan.json')
    require(digest(doc)==digest(schedule()),'changed roster')
    return doc


@lru_cache(None)
def parent(name):
    src = SOURCES[name]
    data = gzip.decompress((src.HERE/'episodes.json.gz').read_bytes())
    doc = json.loads(data)
    require(src.sha(data)==LEDGERS[name] and src.encode(doc)+b'\n'==data, 'changed source')
    card = src.summary(doc)
    require(card['ledger']==LEDGERS[name] and src.encode(card)==src.encode(target.read(src.HERE/'card.json')),
            'changed parent card')
    return doc['records']


def normalize(name,pin,t,item):
    row = item['row']
    physical = row['physical']
    require(row['key']==t['id'] and row['replay']==digest(physical) and row['goal']==t['final'] and
            row['switch'] is (t['initial']!=t['final']) and row['fault'] is t['interrupted'] and
            item.get('room','living')==t['surface'], 'unbound physical trial')
    endpoint = physical['endpoint']
    columns = endpoint['window']
    require(terminal_readout([list(map(int,line)) for line in zip(*columns,strict=True)],None)==endpoint,
            'endpoint columns disagree')
    menu = card131.wire.OPTIONS if name=='living' else card176.model.OPTIONS
    words = card131.live.words(row) if name=='living' else card176.words(item)
    pick,place,_,answer = words
    require(all(v in options or v=='INVALID' for v,options in zip(words,menu,strict=True)), 'unknown choice')
    selected = None if 'INVALID' in (pick,place) else 'ab'[menu[0].index(pick)]+'pr'[menu[1].index(place)]
    ticket = target.bind(pin,t)
    term = physical['process']['terminal']
    checked = dict(ticket=ticket,goal=t['final'],ticks=term['horizon'],strict=term['strict'],
                   commands=physical['commands'],states=physical['states'],windows=dict(zip(ATOMS,columns,strict=True)))
    # Both panels are lockstep, with no live terminal deadline. A valid reply is not evidence of meeting one.
    return dict(ticket=ticket,selected=selected,status='invalid' if answer=='INVALID' else 'accepted',
                answer=None if answer=='INVALID' else answer,physical=checked,replay=digest(checked))


def report(name,split,out=None):
    group = frozen()['panels'][name][split]
    plan,pin = group['plan'],group['pin']
    items = parent(name)
    eligible = [r for r in items if (r['row']['init']==0)==(split=='development')]
    records = [normalize(name,pin,t,r) for t,r in zip(plan['trials'],eligible,strict=True)]
    result = target.score(plan,pin,records)
    if out is not None:
        write(out/(plan['panel']+'-plan.json'),plan)
        write(out/(plan['panel']+'-records.json'),records)
    return result


ROSTER = 'afcda4e99a82955feccd85bd7ed7e5e2ecd7b45948a9f92691a488fa3a8a6981'


PILOT = '6e858540559256ef1b084700726c829f8f48534f8e7fbe7e7311b4bc2f9eda2e'


def check(split,*,write_result=False,out=None):
    require(split in ('development','transfer') and digest(frozen())==ROSTER, 'panel or roster drift')
    if split=='transfer':
        require(digest(check('development'))==PILOT,'missing or different development check')
    if out is not None:
        out.mkdir(parents=True,exist_ok=False)
    doc = {k:report(k,split,out) for k in SOURCES}
    path = HERE/(split+'.json')
    if write_result:
        write(path,doc)
    require(card131.encode(doc)+b'\n'==path.read_bytes().replace(b'\r\n',b'\n'),'different target audit')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=('roster','development','transfer'))
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--out',type=Path)
    args = ap.parse_args()
    if args.action=='roster':
        require(args.out is None,'use the split mode to export')
        if args.write:
            write(HERE/'plan.json',schedule())
        require(digest(frozen())==ROSTER,'changed plan')
        print(ROSTER)
    else:
        doc = check(args.action,write_result=args.write,out=args.out)
        print(args.action,digest(doc))
        for k,v in doc.items():
            print(k,v['all'])
