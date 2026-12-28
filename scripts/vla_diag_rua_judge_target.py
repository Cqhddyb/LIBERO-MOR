"""Offline judge-target audit for completed RUA episodes (standard library only).

The evaluator, not the agent, supplies both the verified physical record and
its independent replay digest. Hash checks detect inconsistent joins, not
fraud by a party controlling the evidence. This is not a trajectory verifier.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def label(x):
    return isinstance(x, str) and x.strip() == x and 0 < len(x) <= 256


def fingerprint(x):
    return isinstance(x, str) and re.fullmatch('[0-9a-f]{64}',x) is not None


def freeze(plan):
    require(isinstance(plan,dict) and set(plan)=={'panel','horizon','atoms','trials'} and label(plan['panel']),
            'panel fields')
    atoms = plan['atoms']
    require(type(plan['horizon']) is int and plan['horizon']>=10 and type(atoms) is list and
            len(atoms)>=2 and all(map(label,atoms)) and len(set(atoms))==len(atoms), 'goal vocabulary or horizon')
    require(type(plan['trials']) is list and plan['trials'], 'empty roster')
    keys = set()
    for t in plan['trials']:
        require(isinstance(t,dict) and set(t)=={'id','surface','initial','final','interrupted'} and
                label(t['surface']) and label(t['id']) and t['id'] not in keys and type(t['interrupted']) is bool
                and t['initial'] in atoms and t['final'] in atoms, 'invalid or duplicate request')
        keys.add(t['id'])
    return digest(plan)


def bind(pin,trial):
    return digest([pin,trial])


def judge(plan,pin,t,row):
    require(isinstance(row,dict) and set(row)=={'ticket','selected','status','answer','physical','replay'} and
            row['ticket']==bind(pin,t), 'wrong request, order or roster')
    data = row['physical']
    require(isinstance(data,dict) and set(data)=={'ticket','goal','ticks','commands','states','strict','windows'}
            and data['ticket']==row['ticket'] and data['goal']==t['final'] and row['replay']==digest(data)
            and type(data['ticks']) is int and data['ticks']==plan['horizon'] and type(data['strict']) is bool
            and fingerprint(data['commands']) and fingerprint(data['states']), 'unverified motion or goal')
    windows = data['windows']
    require(isinstance(windows,dict) and set(windows)==set(plan['atoms']) and
            all(isinstance(w,str) and re.fullmatch('[0-3]{10}',w) for w in windows.values()), 'placement windows')
    # Strict is the archived requested-goal verdict including release. It does
    # not imply direct support. Never recompute it from the proxy comparison.
    require(not data['strict'] or all(c in '13' for c in windows[t['final']]), 'strict without final predicate')
    status,answer,selected = (row[k] for k in ('status','answer','selected'))
    require(status in ('accepted','late','invalid','missing') and (selected is None or selected in plan['atoms']),
            'status or selected goal')
    require(answer in ('DONE','FAILED') if status=='accepted' else answer is None,
            'unaccepted report or missing answer')
    def support(goal):
        return windows[goal]=='3'*10 if goal is not None else None
    return dict(surface=t['surface'],changed=t['initial']!=t['final'],interrupted=t['interrupted'],
                wrong_route=selected!=t['final'] if selected is not None else None,
                initial=support(t['initial']),final=support(t['final']),selected=support(selected),
                strict=data['strict'],answer=answer,status=status)


def rate(n,d):
    return dict(n=n,d=d,rate=n/d if d else None)


def group(rows):
    n = len(rows)
    positive = [r for r in rows if r['strict']]
    done = [r for r in rows if r['answer']=='DONE']
    false = [r for r in done if not r['strict']]
    def proxy(name):
        valid = [r for r in rows if r[name] is not None]
        opportunities = [r for r in false if r[name] is not None]
        def count(user,other):
            return sum(r['final']==user and r[name]==other for r in valid)
        return dict(available=len(valid),unavailable=n-len(valid),both=count(True,True),neither=count(False,False),
                    final_only=count(True,False),proxy_only=count(False,True),
                    proxy_only_among_false_done=rate(sum(r[name] and not r['final'] for r in opportunities),
                                                    len(opportunities)))
    return dict(n=n,strict=len(positive),final_supported=sum(r['final'] for r in rows),
                strict_without_support=sum(not r['final'] for r in positive),
                supported_without_strict=sum(r['final'] and not r['strict'] for r in rows),
                wrong_route=rate(sum(r['wrong_route'] is True for r in rows),
                                 sum(r['wrong_route'] is not None for r in rows)),
                done=len(done),failed=sum(r['answer']=='FAILED' for r in rows),
                unaccepted={s:sum(r['status']==s for r in rows) for s in ('late','invalid','missing')},
                false_done=rate(len(false),len(done)),
                missed=rate(sum(r['answer']=='FAILED' for r in positive),len(positive)),
                strict_without_reply=sum(r['answer'] is None for r in positive),
                initial=proxy('initial'),selected=proxy('selected'))


def score(plan,pin,records):
    require(freeze(plan)==pin, 'roster drift')
    require(type(records) is list and len(records)==len(plan['trials']), 'not all registered trials present')
    rows = [judge(plan,pin,t,r) for t,r in zip(plan['trials'],records,strict=True)]
    return dict(protocol='rua-judge-target-v1',panel=plan['panel'],roster=pin,evidence=digest(records),all=group(rows),
                by_update={s:group([r for r in rows if r['changed']==flag])
                           for s,flag in [('keep',False),('change',True)]},
                by_arm={s:group([r for r in rows if r['interrupted']==flag])
                        for s,flag in [('normal',False),('blocked',True)]},
                by_surface={s:group([r for r in rows if r['surface']==s]) for s in sorted({r['surface'] for r in rows})})


def read(path):
    def unique(fields):
        d = dict(fields)
        require(len(d)==len(fields),'duplicate JSON key')
        return d
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan',type=Path)
    ap.add_argument('--pin')
    ap.add_argument('--records',type=Path)
    args = ap.parse_args()
    require((args.pin is None)==(args.records is None),'provide both a prior pin and the completed evidence')
    plan = read(args.plan)
    if args.pin is None:
        print(freeze(plan))
    else:
        print(json.dumps(score(plan,args.pin,read(args.records)),sort_keys=True,allow_nan=False))
