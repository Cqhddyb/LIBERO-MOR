"""Single-use, read-only observer queries. No motion API and no replay of old answers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

from freeze178 import HERE, encode, evidence, locked, need, packets, parent, sha, skill, verify, write

ROSTER = '98dcacaaa720819267967d3e79d2f4e3ff2ce228502fc1dccbf063e69f329f4c'


def profile(gate):
    parent.host.verify_gate(gate)
    return sha(encode([dict(q,reply=dict(q['reply'],ms=0.)) for q in gate['checks']]))


def partition(plan,part):
    need(part in ('pilot','rest'),'unknown session')
    count = plan['pilot']
    keys = plan['todo'][:count] if part=='pilot' else plan['todo'][count:]
    need(len(set(keys))==len(keys) and not set(keys)&plan['known'].keys(),'duplicate or already asked')
    return keys


def check(plan,catalog,part,session):
    need(set(session)=={'roster','part','gate','rows'} and session['part']==part and
         session['roster']==ROSTER==sha(encode(plan)),'wrong protocol')
    need({profile(x) for x in evidence()['gates'].values()}=={profile(session['gate'])},'different synthetic behavior')
    keys = partition(plan,part)
    need(len(session['rows'])==len(keys),'partial session')
    for key,r in zip(keys,session['rows'],strict=True):
        need(set(r)=={'key','call','wait_ns'} and key==r['key'] and type(r['wait_ns']) is int and
             r['wait_ns']/1e6>=r['call']['reply']['ms'],'wrong request or time')
        verify(catalog[key],plan['bindings'][key],r['call'])
    return sha(encode(session))


def authorize(root,part,pin,plan,index):
    keys = partition(plan,part)
    need(not list(root.glob('*.pending')) and not (root/(part+'.gate')).exists(),'uncertain or repeated session')
    if part=='rest':
        doc = skill.read(HERE/'pilot.json')
        need(pin==check(plan,index,'pilot',doc) and
             encode(doc)==encode(skill.read(root/'pilot.json')),'pilot mismatch')
        for key,row in zip(partition(plan,'pilot'),doc['rows'],strict=True):
            need(encode(skill.read(root/(key+'.settled')))==encode(row),'lost pilot ticket')
    else:
        need(pin is None and not root.exists(),'pilot requires new output root')
    need(not any((root/(k+'.settled')).exists() for k in keys),'duplicate issue')
    return keys


def run(root,private,command,part,pin):
    plan,index,signature = locked()
    need(signature==ROSTER,'wrong frozen panel')
    keys = authorize(root,part,pin,plan,index)
    actual,all_packets = packets(private)
    need(encode(plan)==encode(actual),'changed images or inputs')
    if part=='pilot':
        root.mkdir()
    rows = []
    expected = {profile(g) for g in evidence()['gates'].values()}
    with parent.host.inference(command) as (gate,ask):
        need(expected=={profile(gate)},'different inference session')
        write(root/(part+'.gate'),gate)
        for k in keys:
            path = root/(k+'.pending')
            pair = plan['bindings'][k]
            data = all_packets[k]
            need(sha(data)==pair['query'],'wrong packet')
            write(path,dict(key=k,query=pair['query'],roster=signature,gate=sha(encode(gate))))
            start = time.perf_counter_ns()
            reply = ask(data)
            wait = time.perf_counter_ns()-start
            verify(index[k],pair,reply)
            need(wait/1e6>=reply['reply']['ms'],'bad metering')
            row = dict(key=k,call=reply,wait_ns=wait)
            write(root/(k+'.settled'),row)
            path.unlink()
            rows.append(row)
            if len(rows)%12==0:
                print(part,len(rows),'of',len(keys),flush=True)
    session = dict(roster=signature,part=part,gate=gate,rows=rows)
    sig = check(plan,index,part,session)
    write(root/(part+'.json'),session)
    print('SEALED',part,sig,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('private',type=Path)
    p.add_argument('part',choices=('pilot','rest'))
    p.add_argument('--command',required=True,help='trusted CPU-only inference peer argv as JSON')
    p.add_argument('--pilot')
    a = p.parse_args()
    run(a.root,a.private,json.loads(a.command),a.part,a.pilot)
