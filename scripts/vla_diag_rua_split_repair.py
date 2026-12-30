"""One uninterrupted 42 s episode. No model access, no dependence on a tool's self-reported success."""
from hashlib import sha256
import json
import math
import re

VERSION = 'split-return-crossed-42s-v1'
GOALS = ('ap-br','ar-bp')
ATOMS = ('ap','ar','bp','br')
ARMS = ('keep','reroute_b','regrasp_a','both')
ENDS = (280,560,840)


def need(ok,why):
    if not ok:
        raise ValueError(why)


def pin(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def valid(v):
    return type(v) is str and bool(re.fullmatch('[a-f0-9]{64}',v)) and int(v,16)!=0


def orders(ticket,view,slot,scene,reset,branch):
    need(branch in GOALS and type(slot) is int and slot>=0 and view['tick']==280 and
         valid(reset) and valid(view['before']) and view['before']==view['after_first']==view['after_second'],
         'unbound hand-back')
    base = dict(version=VERSION,source=ticket['source'],slot=slot,scene=scene,reset=reset,
                handback=view['before'],capture=view['capture'],branch=branch)
    return [dict(base,arm=arm,key=pin([base,arm])) for arm in ARMS]


def segment(streams,end):
    return {k:{name:v[:end] for name,v in streams[k].items()} for k in ('atoms','fingers')}


def inspect_streams(s,objects):
    need(len(objects)==len(set(objects))==5 and set(s)=={'atoms','fingers','collateral'} and
         set(s['atoms'])==set(ATOMS) and set(s['fingers'])==set(objects) and
         all(type(v) is str and re.fullmatch('[0-3]{840}',v) for field in ('atoms','fingers')
             for v in s[field].values()),'incomplete tick coverage')
    other = s['collateral']
    need(set(other)=={'contact_ticks','by_body','minimal_effect'} and set(other['by_body'])=={objects[-1]},
         'missing bystander')
    b = other['by_body'][objects[-1]]
    need(set(b)=={'max_mm','max_deg','contact_ticks','within_limits'} and
         all(type(b[k]) in (int,float) and math.isfinite(b[k]) and b[k]>=0 for k in ('max_mm','max_deg')) and
         b['max_deg']<=180 and type(b['contact_ticks']) is type(other['contact_ticks']) is int and
         840-s['fingers'][objects[-1]].count('0')<=b['contact_ticks']==other['contact_ticks']<=840 and
         b['within_limits'] is (max(b['max_mm'],b['max_deg'])<=10+1e-9) and
         other['minimal_effect'] is (b['within_limits'] and b['contact_ticks']<=2),'inconsistent collateral evidence')


def verify(t,row,objects,original):
    d = row['physical']
    need(set(row)=={'ticket','physical','replay','elapsed_ns'} and pin(t)==pin(row['ticket']) and
         pin(d)==row['replay'] and type(row['elapsed_ns']) is list and len(row['elapsed_ns'])==3 and
         all(type(k) is int and k>0 for k in row['elapsed_ns']),'different execution or replay')
    need(set(d)=={'commands','states','ends','events','modes','streams','sim_us'} and
         type(d['sim_us']) is int and d['sim_us']==42_000_000 and
         all(len(d[k])==3 and all(map(valid,d[k])) for k in ('commands','states','ends')) and
         d['commands'][0]==t['source']['prefix'] and d['ends'][0]==t['handback'],'wrong horizon or prefix')
    inspect_streams(d['streams'],objects)
    need(segment(d['streams'],280)==segment(original['streams'],280) and
         d['events'][0]==original['events'][0],'previous first placement changed')
    need(t['arm'] in ARMS and len(d['modes'])==3 and d['modes'][0]=='prefix' and
         d['modes'][1] in (('move','unsupported') if t['arm'] in ARMS[2:] else ('idle',)) and
         d['modes'][2] in ('move','unsupported'),'invalid transfer mode')
    for q,(obj,event) in enumerate(zip(objects[:1]*2+objects[1:2],d['events'],strict=True)):
        contact = d['streams']['fingers'][obj][280*q:280*(q+1)].find('333')
        need(len(event)==3 and event[0]==(None if contact<0 else contact+3),'inconsistent grasp')
        prev = 3
        for value in event:
            need(value is None or (type(value) is int and prev<=value<=280),'invalid motion event')
            prev = 281 if value is None else value
    return True


def crossed(rows):
    """No intervention may affect an earlier segment. Four independent executions are required."""
    need([r['ticket']['arm'] for r in rows]==list(ARMS) and
         len({r['ticket']['key'] for r in rows})==4 and
         len({pin({k:v for k,v in r['ticket'].items() if k not in ('arm','key')}) for r in rows})==1,
         'incomplete matched branches')
    for end,group in ((280,rows),(560,rows[:2]),(560,rows[2:])):
        keys = set()
        for row in group:
            d = row['physical']
            keys.add(pin([segment(d['streams'],end)]+[d[k][:end//280] for k in
                         ('commands','states','ends','events','modes')]))
        need(len(keys)==1,'future action changed earlier execution')
    return True


def rescore(goal,streams,objects):
    """objects = A, B, tray, basket, bystander. Window end ticks are inclusive, starting at one."""
    need(goal in GOALS,'split goals only')
    inspect_streams(streams,objects)
    atoms = streams['atoms']
    a,b = goal.split('-')
    other = 'ap' if a=='ar' else 'ar'
    clean = [all(v=='0' for v in mask) for mask in zip(*streams['fingers'].values(),strict=True)]

    def held(k,t):
        return all(clean[t-10:t]) and all(c in '13' for c in atoms[k][t-10:t])

    ready,wrong = held(a,280),held(other,280)
    start = ('ambiguous' if wrong else 'ready') if ready else ('wrong_bin' if wrong else 'unconfirmed')
    dual = ''.join('1' if free and x in '13' and y in '13' else '0'
                   for free,x,y in zip(clean,atoms[a],atoms[b],strict=True))
    run = dual.find('1'*10)
    first = run+10 if run>=0 else None
    stable = dual.endswith('1'*10)
    col = streams['collateral']
    return dict(start=start,a560=held(a,560),a840=held(a,840),b840=held(b,840),strict=stable,
                first_strict=first,strict20=dual[first:first+20]=='1'*20 if first and first<=820 else None,
                lost=not stable if first else None,other_run3=bool(re.search('[123]{3}',streams['fingers'][objects[-1]])),
                touched=col['contact_ticks']>0,minimal_effect=col['minimal_effect'],
                supported=all(atoms[k].endswith('3'*10) for k in (a,b)),
                opposite=any(set(atoms[k][-10:]) & set('13') for k in set(ATOMS)-{a,b}))
