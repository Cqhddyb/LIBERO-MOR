"""Independent CPU ledger reader. No benchmark, physics, policy or renderer imports."""
import argparse
from collections import Counter
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-267-atlas-tabletop-witness'))
import independent267 as split
from independent267 import digest,load,require

PLAN = 'df2735ae2346206c99ad357a62624bbc71f49d59bd9f9fdd2964102d5c9ab1ba'
PILOT = '6248d34a16f832755d63df6cace3e9aee7b7adba06e0e51076e3fc4d65129d77'
REST = '11b62a14cdb5cba478417d648aa4ae4baef228823d67bc72d3036a4cab6d0df3'


def count(i,j,row):
    require(set(row)=={'ticket','physical','replay'} and digest(row['ticket'])==digest(dict(
            index=i,key=j['key'],roster=PLAN)))
    d = row['physical']
    require(digest(d)==row['replay'] and set(d)=={'reset','commands','states','sim_us','release_mm','events','streams'})
    require(d['reset']==j['reset'] and type(d['sim_us']) is int and d['sim_us']==28000000 and
            all(re.fullmatch('[0-9a-f]{64}',d[k]) for k in ('commands','states')))
    xy = d['release_mm']
    require(len(xy)==2 and all(len(pt)==2 and all(type(x) is int and abs(x)<5000 for x in pt) for pt in xy))
    require(abs(math.dist(*xy)-(120,math.hypot(56,56))[i%2])<2)
    _,surface,a,b = j['scene'].split('--')
    a,b = a+'_1',b+'_1'
    tray,basket,cup = 'wooden_tray_1','basket_1','white_yellow_mug_1'
    others = {cup,(basket,tray)[i%2]}
    require(surface in split.TABLES and j['goal']==('ap-bp','ar-br')[i%2])
    s = d['streams']
    require(set(s)=={'atoms','fingers','robot','collateral'})
    atoms,fingers,robot,side = (s[k] for k in ('atoms','fingers','robot','collateral'))
    require(set(atoms)=={'ap','bp','ar','br'} and set(fingers)=={a,b,tray,basket,cup} and set(robot)==others)
    require(all(re.fullmatch('[0-3]{560}',v) for v in [*atoms.values(),*fingers.values()]) and
            all(re.fullmatch('[01]{560}',v) for v in robot.values()))
    touch = {k:{i for i,v in enumerate(seq,1) if int(v)} for k,seq in fingers.items()}
    bodies = side['by_body']
    require(set(side)=={'contact_ticks','by_body','minimal_effect'} and set(bodies)==others)
    impact,limited = set(),True
    for name in others:
        state = bodies[name]
        hits = {i for i,v in enumerate(robot[name],1) if int(v)}
        require(touch[name]<=hits and set(state)=={'max_mm','max_deg','contact_ticks','within_limits'})
        impact.update(hits)
        require(type(state['contact_ticks']) is int and len(hits)==state['contact_ticks'])
        require(all(type(state[k]) in (float,int) and math.isfinite(state[k]) and state[k]>=0
                    for k in ('max_mm','max_deg')) and state['max_deg']<=180)
        ok = state['max_mm']<=10.000000001 and state['max_deg']<=10.000000001
        require(state['within_limits'] is ok)
        limited &= ok
    minor = limited and len(impact)<3
    require(type(side['contact_ticks']) is int and side['contact_ticks']==len(impact) and side['minimal_effect'] is minor)
    events = d['events']
    require(len(events)==2)
    for start,obj,e in zip((0,280),(a,b),events,strict=True):
        part = fingers[obj][start:start+280]
        active = {t for t in range(3,281) if part[t-3:t]=='333'}
        known = [t for t in e if t is not None]
        require(e==sorted(known)+[None]*(3-len(known)) and len(e)==3 and e[0]==min(active,default=None) and
                all(type(t) is int and t in active for t in known))
    grip,lift,carry = [None not in pair for pair in zip(*events,strict=True)]
    requested = set(j['goal'].split('-'))
    native = {k:{t for t,v in enumerate(seq,1) if v in '13'} for k,seq in atoms.items()}
    goal = set.intersection(*(native[k] for k in requested))
    final = set(range(551,561))
    released = not final.intersection(touch[a]|touch[b])
    supported = all(atoms[k][550:]=='3'*10 for k in requested)
    wrong = any(final & native[k] for k in set(atoms)-requested)
    clean = goal-set.union(*touch.values())
    strict = final<=clean
    first = next((i for i in range(10,561) if clean.issuperset(range(i-9,i+1))),None)
    followed = first is not None and first<=540
    contacts = set.union(*(touch[o] for o in others))
    return dict(strict=strict,first_strict=first,followed=followed,
                strict20=clean.issuperset(range(first+1,first+21)) if followed else None,
                lost=not strict if first is not None else None,tolerant=final<=goal and released and minor,
                supported=supported,reversed_predicate=wrong,
                other_run3=any(t+1 in contacts and t+2 in contacts for t in contacts),
                both_gripped=grip,both_lifted=lift,both_carried=carry,
                witnessed=carry and strict and supported and not wrong)


def inputs(full):
    prior = split.verify(True)
    original = load(split.HERE/'plan.json.gz',split.ROSTER)['jobs']
    earlier = load(split.HERE/'pilot.json')+load(split.HERE/'rest.json.gz')
    current = load(HERE/'plan.json.gz',PLAN)
    require(current['parent']==split.ROSTER and current['reset']==split.CPU and current['steps']==560 and
            current['pilot']==8 and current['hz']==20 and digest(earlier)==prior['receipts'])
    rows = load(HERE/'pilot.json',PILOT)
    if full:
        require(REST is not None)
        rows += load(HERE/'rest.json.gz',REST)
    size = 350 if full else 8
    jobs = current['jobs'][:size]
    require(len(rows)==len(jobs)==size and len({r['physical']['states'] for r in rows})==size)
    for j,old in zip(jobs,original[:size],strict=True):
        require(all(j[k]==old[k] for k in ('slot','scene','start','seed','reset','trace','end')) and
                j['request']==j['start']+'--'+j['goal'])
        _,_,a,b = j['scene'].split('--')
        dest = 'wooden_tray' if j['goal']=='ap-bp' else 'basket'
        require(j['semantic']==digest(sorted([['in',k+'_1',dest+'_1_contain_region'] for k in (a,b)])))
    return jobs,rows,original[:size],earlier[:size]


def local(job,record,axis):
    streams = record['physical']['streams']
    code = job['goal'].split('-')[axis]
    wrong = code[0]+('p' if code[1]=='r' else 'r')
    name = job['scene'].split('--')[axis+2]+'_1'
    return (streams['atoms'][code].endswith('3'*10) and streams['fingers'][name].endswith('0'*10)
            and not set('13').intersection(streams['atoms'][wrong][-10:]))


def recount(full):
    jobs,rows,before,refs = inputs(full)
    flags = [count(i,j,r) for i,(j,r) in enumerate(zip(jobs,rows,strict=True))]
    baseline = [split.count(i,j,r) for i,(j,r) in enumerate(zip(before,refs,strict=True))]
    both,slots,edges = [],[],[]
    for i in range(0,len(jobs),2):
        cases = [(jobs[i],rows[i],flags[i]),(before[i],refs[i],baseline[i]),
                 (before[i+1],refs[i+1],baseline[i+1]),(jobs[i+1],rows[i+1],flags[i+1])]
        require(len({j['reset'] for j,_,_ in cases})==1)
        if flags[i]['witnessed'] and flags[i+1]['witnessed']:
            both.append(jobs[i]['slot'])
        if all(f['witnessed'] for _,_,f in cases):
            slots.append(jobs[i]['slot'])
        for left,right,axis in ((0,1,1),(2,3,1),(0,2,0),(1,3,0)):
            pair = (cases[left],cases[right])
            edges.append(dict(axis=axis,changed=all(local(j,r,axis) for j,r,_ in pair),
                              fixed=all(local(j,r,1-axis) for j,r,_ in pair),
                              strict=all(f['strict'] for _,_,f in pair),witness=all(f['witnessed'] for _,_,f in pair)))
    return dict(plan=PLAN,receipts=digest(rows),verdicts=digest(flags),controls=len(flags),
                totals={k:sum(f[k] is True for f in flags) for k in flags[0] if k!='first_strict'},
                paired_slots=both,square_slots=slots,edges={axis:{k:sum(e[k] for e in edges if e['axis']==i)
                       for k in ('changed','fixed','strict','witness')} for i,axis in enumerate('AB')})


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('scope',choices=('pilot','full'))
    full = parser.parse_args().scope=='full'
    doc = recount(full)
    if full:
        require(digest(doc)==digest(load(HERE/'card.json')['core']))
    print(doc['receipts'],doc['totals'],len(doc['square_slots']),doc['edges'])
