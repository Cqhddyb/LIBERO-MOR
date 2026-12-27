"""Deduplicate the two continuations of each actual control history before consulting outcomes."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

from source179 import ACTIONS, HERE, OPEN, PINS, PLAN, PROTOCOL, SOURCE, encode, live, motion_key, need
from source179 import opportunity, room, sha, skill, stream
import card176 as parent


@lru_cache(None)
def records():
    raw = gzip.decompress((parent.HERE/'episodes.json.gz').read_bytes())
    need(sha(raw)==parent.checked()['ledger']==SOURCE,'wrong online panel')
    return json.loads(raw)['records']


def original(i,record,pin):
    c = PLAN[i]
    row = record['row']
    p = row['physical']
    pick,place,action,_ = live.words(row)
    need(action in ACTIONS and row['key']==c.key and pin['requested']==p['requested'] and
         pin['applied']==p['commands'] and pin['replay']==row['replay'] and
         (pin['first_tail']==OPEN)==(action=='RETRY'),'mismatched action trace')
    if not c.fault:
        # Every normal action here was the already verified 175 controller, even on a wrong pickup.
        g = 'ab'[live.wire.OPTIONS[0].index(pick)]+'pr'[live.wire.OPTIONS[1].index(place)]
        fixed = room.FIXED[c.room,c.init,g]['motion']['physical']
        need(action=='RETRACT' and fixed['commands']==p['commands'] and fixed['states']==p['states'],
             'cannot exclude an earlier 175 motion')
    src = dict(index=i,key=c.key,fault=c.fault,tools=[pick,place],requested_prefix=pin['prefix'],
               prefixes=p['prefixes'],held=p['held'],grip_blocks=p['grip_blocks'][:12])
    return src,action


def build(pins):
    need(sha(encode(pins)+b'\n')==PINS and set(pins)=={c.key for c in PLAN},'unexpected tapes')
    facts,observed,labels = [],{},{}
    for i,r in enumerate(records()):
        c = PLAN[i]
        src,word = original(i,r,pins[c.key])
        key = motion_key(src,word)
        p = r['row']['physical']
        old = observed.setdefault(key,i)
        need(stream(records()[old]['row']['physical'])==stream(p),'same branch changed stream')
        old_label = labels.setdefault((key,c.goal),i)
        need(records()[old_label]['row']['physical']==p,'conflicting physical judgment')
        facts.append((src,word))
    need(len(facts)==80 and len({tuple(stream(r['row']['physical'])) for r in records()})==len(observed),
         'unstable physical identity')
    cases,cells,jobs = [],{},{}
    for i,(src,word) in enumerate(facts):
        c = PLAN[i]
        a = i-i%2
        reason = parent.reason(records()[a],records()[a+1])
        case = dict(index=i,request=c.key,history=opportunity(src),selected=word,goal=c.goal,room=c.room,
                    init=c.init,fault=c.fault,feedback=reason,actions={})
        cases.append(case)
        for action in ACTIONS:
            k = motion_key(src,action)
            label = sha(encode([k,c.goal]))
            case['actions'][action] = label
            seen = labels.get((k,c.goal))
            old = observed.get(k)
            ref = dict(motion=k,goal=c.goal,source=seen,
                       origin='online' if seen is not None else 'rejudge' if old is not None else 'new')
            need(cells.setdefault(label,ref)==ref,'conflicting action label')
            if seen is not None:
                continue
            job = jobs.setdefault(k,dict(key=k,source=src,action=action,masks={},reuse=old,
                known=stream(records()[old]['row']['physical']) if old is not None else None))
            mask = records()[i]['row']['physical']['target_mask']
            need(job['masks'].setdefault(c.goal,mask)==mask and
                 all(src[n]==job['source'][n] for n in ('held','grip_blocks')),'changed hand-back')
    ordered = list(jobs.values())
    n = sum(PLAN[j['source']['index']].init==0 for j in ordered)
    need(all((i<n)==(PLAN[j['source']['index']].init==0) for i,j in enumerate(ordered)) and
         len(observed)+sum(j['reuse'] is None for j in ordered)==2*len({c['history'] for c in cases}),
         'incomplete physical branch cover')
    return dict(protocol=PROTOCOL,ledger=SOURCE,pins=pins,cases=cases,cells=cells,jobs=ordered,development=n)


def checked():
    spec = skill.read(HERE/'freeze.json')
    need(encode(build(spec['pins']))==encode(spec),'altered schedule')
    return spec,sha(encode(spec)+b'\n')


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--pins':
        live.save(HERE/'freeze.json',build(skill.read(Path(sys.argv[2]),PINS)))
    spec,pin = checked()
    print('schedule',pin,'cases',len(spec['cases']),'unique histories',len({c['history'] for c in spec['cases']}))
    print('judgments',Counter(x['origin'] for x in spec['cells'].values()),'dev jobs',spec['development'],
          'jobs',len(spec['jobs']),'known tapes',sum(j['reuse'] is not None for j in spec['jobs']))
