"""Identify actual hand-backs with two physical continuations before regrading retention."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-179-rua-tray-recoverability'))
from source179 import PLAN, SOURCE, checked_tape, command_hash, encode, live, need, pc, room, sha, skill
from vla_diag_rua_intent import discriminates, retain

PROTOCOL = 'tray-physical-intents-180-v1'
PARENT = '029c97efa57e5a26fb93d89c0f1424a03336a05e300aec44069fd01e19ffe060'
ACTIONS = dict(direct='RETRY',delegate='RETRACT')
N = 36
PIN = '52e7ce2a1625bae931709b9fd932c1ab370c094ae9dfba20f35e8c49192edc0a'


def freeze():
    import card179 as base
    spec,_ = base.frozen.checked()
    report = base.recount()
    need(sha(encode(report)+b'\n')==PARENT,'unrecognized evidence')
    docs = json.loads(gzip.decompress((base.HERE/'branches.json.gz').read_bytes()))
    judgments = base.judgments(spec,docs)
    online = base.frozen.records()
    states,excluded = [],[]
    for i in range(1,len(PLAN),2):
        c = PLAN[i]
        case = spec['cases'][i]
        r = online[i]['row']
        need(case['request']==r['key']==c.key and c.fault,'unexpected request')
        if case['feedback']!='eligible':
            excluded.append(dict(index=i,request=c.key,reason=case['feedback']))
            continue
        d = r['online']['decisions'][2]
        item,receiver = c.trial.scene.assignments(c.goal)[0]
        need(r['physical']['held']==[live.bank.inst(item)] and r['physical']['target_mask']==3,
             'requested object not held alone')
        branches = {}
        for arm,word in ACTIONS.items():
            label = case['actions'][word]
            cell = spec['cells'][label]
            p = judgments[label]
            path = r['key'] if cell['origin']=='online' else cell['motion']
            need(cell['goal']==c.goal and p['target_mask']==3 and p['prefixes']==r['physical']['prefixes']
                 and p['held']==r['physical']['held'] and p['changed']==list(range(221,241)),'wrong physical fork')
            proof = dict(requested=p['requested'],commands=p['commands'],states=p['states'],prefix=p['prefixes']['240'],
                         asked240=spec['pins'][c.key]['prefix'],opening=d['opening'],target_mask=3,
                         process=sha(encode(p['process'])),strict=p['process']['terminal']['strict'])
            branches[arm] = dict(key=path,online=cell['origin']=='online',label=label,proof=proof)
        direct = judgments[case['actions']['RETRY']]['endpoint']
        unique = all(direct[k][c.goal] and sum(direct[k].values())==1 for k in ('predicates','supported'))
        need(branches['direct']['proof']['commands']!=branches['delegate']['proof']['commands'] and
             branches['direct']['proof']['states']!=branches['delegate']['proof']['states'] and
             sum(b['online'] for b in branches.values())==1,'missing opposite action')
        states.append(dict(slot=len(states),index=i,key=case['history'],request=r['key'],room=c.room,layout=c.init,
                           goal=c.goal,item=item,landing=receiver,rgb=d['rgb'],unique_support=unique,branches=branches))
    need(len(states)==len({s['key'] for s in states})==len({tuple(s['rgb']) for s in states})==N and
         len({b['proof']['commands'] for s in states for b in s['branches'].values()})==2*N and
         len(excluded)==4 and sum(not s['layout'] for s in states)==8,'changed or repeated opportunity')
    return dict(version=PROTOCOL,source=SOURCE,parent=PARENT,states=states,excluded=excluded)


@lru_cache(None)
def locked():
    plan = skill.read(HERE/'freeze.json',PIN)
    need(plan['version']==PROTOCOL and plan['source']==SOURCE and plan['parent']==PARENT and
         len(plan['states'])==N,'wrong opportunity ledger')
    return plan


def slots(shard):
    need(type(shard) is int and -1<=shard<4,'unknown partition')
    return [0] if shard==-1 else list(range(1+shard,N,4))


def judge(i,doc):
    need(type(i) is int and 0<=i<N,'unknown opportunity')
    s = locked()['states'][i]
    need(set(doc)=={'slot','key','actions'} and doc['key']==s['key'] and type(doc['slot']) is int and
         doc['slot']==s['slot']==i and doc['actions'].keys()==ACTIONS.keys(),'incomplete opportunity')
    table = {}
    for arm,d in doc['actions'].items():
        b = s['branches'][arm]
        need(set(d)=={'proof','window'} and encode(d['proof'])==encode(b['proof']),'wrong original motion')
        held = retain(d['window'])
        need(all(t['grip']==(1 if arm=='delegate' else -1) for t in d['window']),'wrong final command')
        table[arm] = dict(release=b['proof']['strict'],retain=b['proof']['target_mask']==3 and held)
    ok = discriminates(table)
    return dict(slot=i,key=s['key'],room=s['room'],layout=s['layout'],item=s['item'],landing=s['landing'],
                table=table,eligible=ok,visual=ok and s['unique_support'],
                min_rise_m=min(x['delta_z'] for x in doc['actions']['delegate']['window']))


def paired(states):
    groups = defaultdict(dict)
    for s in states:
        if s['visual']:
            cells = groups[s['room'],s['layout'],s['landing']]
            need(s['item'] not in cells,'duplicate visual target')
            cells[s['item']] = s['slot']
    return [[v['chocolate_pudding'],v['cream_cheese']] for v in groups.values() if len(v)==2]


if __name__=='__main__':
    spec = freeze()
    if sys.argv[1:]==['--freeze']:
        live.save(HERE/'freeze.json',spec)
    print('pin',sha(encode(spec)+b'\n'),'opportunities',len(spec['states']),'excluded',len(spec['excluded']))
    if sys.argv[1:]!=['--freeze']:
        need(encode(spec)==encode(locked()),'reconstruction drift')
