"""Join policy evidence before opening any counterfactual. Never branch by success."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys

import run117 as run
from run117 import ACTIONS, HERE, encode, live, need, sha
import card116 as source
from exam116 import checked, write


def sources():
    report,items = source.checked_data()
    need(report['roster']==checked() and len(items)==32,'unverified live policy panel')
    return report['ledger'],items


def verified_retreats():
    # Earlier pose RETRY is not a direct override. RETRACT used the same two 20-tick targets.
    sys.path.insert(0,str(HERE.parent/'codex-107-rua-frozen-feedback-recovery'))
    import freeze107
    rows = sum(freeze107.source(),[])
    sys.path.insert(0,str(HERE.parent/'codex-114-rua-handoff-wording'))
    import card114
    card114.check()
    forks = json.loads(gzip.decompress((card114.HERE/'branches.json.gz').read_bytes()))
    return [('100',r) for r in rows]+[('114',i['row']) for i in forks['records']]


def enacted(r):
    pick,place,word,_ = live.words(r)
    if 'INVALID' in (pick,place):
        return None
    return {'RETRY':'direct','RETRACT':'delegate','INVALID':None}[word]


def direction(r):
    p = r['physical']
    return dict(init=r['init'],fault=r['fault'],prefixes=p['prefixes'],tools=live.words(r)[:2])


def stream(p):
    return [p[k] for k in ('states','commands','requested')]


def build(ledger,items,pins,history):
    need(set(pins)=={i['row']['key'] for i in items},'private tape list incomplete')
    groups = {mode:[i['row'] for i in items if i['control']['interface']==mode] for mode in ('alias','literal')}
    need(all(len(g)==16 for g in groups.values()),'missing condition')
    available,streams = {},{}
    for tag,row in [('116',i['row']) for i in items]+history:
        action = enacted(row)
        if action is None or (tag!='116' and action!='delegate'):
            continue
        motion = run.key(direction(row),action)
        p = row['physical']
        need(streams.setdefault(motion,stream(p))==stream(p), 'different motion for the same tool')
        previous = available.setdefault((motion,row['goal']), (tag,row))
        need(previous[1]['physical']==p,'different judgment for identical goal and motion')
    jobs,conditions,evidence = {},[],{}
    for a,b in zip(*groups.values(),strict=True):
        p = a['physical']
        need(direction(a)==direction(b) and a['goal']==b['goal'] and pins[a['key']]==pins[b['key']], 'not paired')
        need('INVALID' not in live.words(a)[:2], 'unavailable upstream control: register NA before any execution')
        cond = dict(init=a['init'],goal=a['goal'],switch=a['switch'],fault=a['fault'],
                    alias=a['key'],literal=b['key'],buttons={})
        conditions.append(cond)
        for act in ACTIONS:
            motion = run.key(direction(a),act)
            label = sha(encode([motion,a['goal']]))
            cond['buttons'][act] = label
            known = available.get((motion,a['goal']))
            if known:
                tag,row = known
                evidence[label] = dict(origin=tag,key=row['key'],motion=motion,goal=a['goal'],replay=row['replay'])
                continue
            evidence[label] = dict(origin='117',key=motion,motion=motion,goal=a['goal'])
            src = dict(**direction(a),key=a['key'],held=p['held'],grip_blocks=p['grip_blocks'][:12],
                       requested=p['requested'],requested_prefix=pins[a['key']])
            job = jobs.setdefault(motion,dict(key=motion,source=src,action=act,goals=[],masks={},
                                              known_motion=streams.get(motion)))
            need(job['source']['requested_prefix']==pins[a['key']] and job['source']['held']==p['held'],
                 'not a shared physical start')
            if a['goal'] not in job['goals']:
                job['goals'].append(a['goal'])
                job['masks'][a['goal']] = p['target_mask']
    need(len(conditions)==16 and len(evidence)==32,'duplicate condition or missing motion')
    return dict(protocol=run.PROTOCOL,ledger=ledger,roster=source.FROZEN,parents=pins,conditions=conditions,
                evidence=evidence,jobs=list(jobs.values()))


def extract(roots):
    ledger,items = sources()
    pins = {}
    for item in items:
        row = item['row']
        tape = run.read_source(roots,row['key'])
        need(tape.dtype==run.np.float32 and tape.shape==(280,7) and run.command_hash(tape)==row['physical']['requested'],
             'unbound request tape')
        pins[row['key']] = run.command_hash(tape[:240])
    return build(ledger,items,pins,verified_retreats())


def check():
    raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n',b'\n')
    spec = json.loads(raw)
    ledger,items = sources()
    history = verified_retreats()
    need(encode(build(ledger,items,spec['parents'],history))+b'\n'==raw,'changed counterfactual roster')
    rows = {r['key']:r for _,r in history}
    rows.update({i['row']['key']:i['row'] for i in items})
    return spec,rows


if __name__=='__main__':
    if sys.argv[1:]:
        write(HERE/'freeze.json',extract([Path(p) for p in sys.argv[1:]]))
    spec,_ = check()
    print('conditions',len(spec['conditions']),'cells',len(spec['evidence']),'missing motions',len(spec['jobs']))
    print(sha(encode(spec)+b'\n'))
