"""Recount the logged two-bin events without importing any benchmark, model or simulator code."""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROSTER = '3604bb6ae9c1124549ecc1cb07d41324017d12d3458f496c7764d286fc285c0c'
PILOT = '3b4abf816b21229c67e6df62bb874a1d87f491ce33c2a86dbfef9f5fa06b8eb7'


SOURCE = HERE.parent/'codex-264-atlas-tabletop-sorting'
TABLES = ('main','kitchen','living','study')
CPU = '101c0ab00208ca424c3028fe64d3ee13fac18f642d91b94e1f52d852fae86103'
PARENT = '2ffc5e122053b7ecbdd0842469f885de10cfbad9a45663f90fc13702922103ae'


def digest(doc):
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def require(condition):
    if not condition:
        raise ValueError('incomplete or inconsistent sorting evidence')


def count(i,j,row):
    ticket = dict(index=i,key=j['key'],roster=ROSTER)
    require(set(row)=={'ticket','physical','replay'})
    d = row['physical']
    require(set(d)=={'commands','states','sim_us','events','streams'} and type(d['sim_us']) is int)
    require(set(d['streams'])=={'atoms','fingers','collateral'} and len(d['events'])==2)
    require(digest(ticket)==digest(row['ticket']) and digest(d)==row['replay'] and d['sim_us']==28_000_000)
    require(all(re.fullmatch('[a-f0-9]{64}',d[k]) for k in ('states','commands')))
    prefix,surface,x,y = j['scene'].split('--')
    require(prefix=='two-bins' and surface in TABLES and j['goal']==('ap-br','ar-bp')[i%2])
    a,b = x+'_1',y+'_1'
    spare = 'white_yellow_mug_1'
    f = d['streams']['fingers']
    placements = d['streams']['atoms']
    require(set(f)=={a,b,spare,'wooden_tray_1','basket_1'} and set(placements)=={'ap','ar','bp','br'})
    require(all(re.fullmatch('[0-3]{560}',s) for s in [*f.values(),*placements.values()]))
    have = set(j['goal'].split('-'))
    missed = set(placements)-have
    native = {k:{t for t,c in enumerate(seq) if int(c)%2} for k,seq in placements.items()}
    good = set.intersection(*(native[k] for k in have))
    window = set(range(550,560))
    touches = {k:{t for t,c in enumerate(seq) if int(c)} for k,seq in f.items()}
    clean = good-set.union(*touches.values())
    first = next((t for t in range(10,561) if clean.issuperset(range(t-10,t))),None)
    strict = window<=clean
    followed = first is not None and first<=540
    support = all(placements[k][550:]=='3'*10 for k in have)
    wrong = any(window & native[k] for k in missed)
    side = d['streams']['collateral']
    require(set(side)=={'by_body','contact_ticks','minimal_effect'} and type(side['contact_ticks']) is int)
    obj = side['by_body'][spare]
    require(set(obj)=={'max_mm','max_deg','contact_ticks','within_limits'} and type(obj['contact_ticks']) is int)
    require(set(side['by_body'])=={spare} and len(touches[spare])<=obj['contact_ticks']==side['contact_ticks']<=560)
    require(all(type(obj[k]) in (int,float) and math.isfinite(obj[k]) and obj[k]>=0 for k in ('max_mm','max_deg')) and obj['max_deg']<=180)
    limited = max(obj['max_mm'],obj['max_deg'])<=10.000000001
    minor = limited and obj['contact_ticks']<3
    require(limited is obj['within_limits'] and minor is side['minimal_effect'])
    released = not (window & (touches[a]|touches[b]))
    for offset,(name,e) in enumerate(zip((a,b),d['events'],strict=True)):
        seq = f[name][offset*280:offset*280+280]
        allowed = {t for t in range(3,281) if seq[t-3:t]=='333'}
        require(len(e)==3 and e[0]==min(allowed,default=None))
        seen = [v for v in e if v is not None]
        require(e==sorted(seen)+[None]*(3-len(seen)) and all(type(t) is int and t in allowed for t in seen))
    grip,lift,carry = [all(v is not None for v in column) for column in zip(*d['events'],strict=True)]
    return dict(strict=strict,first_strict=first,followed=followed,
                strict20=clean.issuperset(range(first,first+20)) if followed else None,
                lost=not strict if first is not None else None,tolerant=window<=good and released and minor,
                supported=support,reversed_predicate=wrong,other_run3=bool(re.search('[123]{3}',f[spare])),
                both_gripped=grip,both_lifted=lift,both_carried=carry,
                witnessed=carry and strict and support and not wrong)


def load(path,pin=None):
    raw = path.read_bytes()
    data = gzip.decompress(raw) if path.suffix=='.gz' else raw.replace(b'\r\n',b'\n')
    doc = json.loads(data)
    require(data.endswith(b'\n') and hashlib.sha256(data[:-1]).hexdigest()==digest(doc))
    require(pin is None or digest(doc)==pin)
    return doc


def bind(jobs,plan,cpu):
    require(cpu['plan']==PARENT and cpu['passed']==[i for i in range(180) if i not in (54,62,69,75,80)])
    require(len(jobs)==350 and len({v['key'] for v in jobs})==350)
    for i,j in enumerate(jobs):
        slot = cpu['passed'][i//2]
        reset = cpu['rows'][slot]
        original = plan['jobs'][slot]
        task = original['tasks'][i%2]
        require(reset['ticket']==dict(plan=PARENT,stage='cpu',slot=slot,start=original['start_id'],tasks=original['tasks']))
        left,right = reset['branches']
        require(digest(left)==digest(right))
        expected = dict(slot=slot,scene=original['scene'],start=original['start_id'],seed=original['seed'],
                        goal=plan['goals'][i%2],request=task['request_id'],semantic=task['semantic_id'],
                        bddl=task['bddl_sha256'],reset=digest(left),trace=left['state']['trace'],
                        end=left['state']['end'],key=j['key'])
        require(digest(expected)==digest(j) and j['scene'].split('--')[1] in TABLES)


def groups(jobs,flags,history):
    yes = {i for i,item in enumerate(flags) if item['witnessed']}
    require(len(jobs)==len(flags) and len(jobs)%2==0)
    paired = sorted(i for i in yes if (i^1) in yes)
    seen = defaultdict(set)
    for i in paired:
        seen[jobs[i]['semantic']].add(jobs[i]['scene'].split('--')[1])
    hist = {str(n):[0]*5 for n in range(3)}
    for m,n in history.items():
        hist[str(n)][len(seen.get(m,()))] += 1
    by_room = {}
    for room in TABLES:
        indices = [i for i,j in enumerate(jobs) if j['scene'].split('--')[1]==room]
        hits = [sum(k in yes for k in (i,i+1)) for i in indices[::2]]
        by_room[room] = dict(n=len(indices),witnessed=sum(hits),both=hits.count(2),one=hits.count(1),neither=hits.count(0))
    totals = {k:sum(v[k] is True for v in flags) for k in flags[0] if k!='first_strict'}
    totals.update(n=len(jobs),ever_strict=sum(v['first_strict'] is not None for v in flags),
                  witnessed_semantics=len({jobs[i]['semantic'] for i in yes}))
    return dict(all=totals,balanced_semantics=len(seen),balanced_requests=len(paired),
                witnessed_slots=[jobs[i]['slot'] for i in paired[::2]],by_surface=by_room,
                by_previous_surfaces=hist,unconfirmed=sorted(set(range(len(jobs)))-yes))


def verify(full):
    roster = load(HERE/'plan.json.gz',ROSTER)
    plan = load(SOURCE/'plan.json',PARENT)
    require(roster['source']==CPU and roster['steps']==560 and roster['hz']==20)
    bind(roster['jobs'],plan,load(SOURCE/'cpu.json.gz',CPU))
    docs = load(HERE/'pilot.json',PILOT)
    require(len(docs)==8)
    if full:
        docs += load(HERE/'rest.json.gz','4caea2abcb7372af36a0b0802e966a7c05d9a788f65199d9748e969b91d5bb07')
        require(len(docs)==350)
    jobs = roster['jobs'][:len(docs)]
    require(len({r['physical']['states'] for r in docs})==len(docs))
    flags = [count(i,j,row) for i,(j,row) in enumerate(zip(jobs,docs,strict=True))]
    s = groups(jobs,flags,plan['prior_surfaces'] if full else {})
    if full:
        card = load(HERE/'card.json')
        require(card['receipts']==digest(docs) and card['verdicts']==digest(flags) and card['plan']==ROSTER)
        require(card['controls']==350 and card['new_policy_trials']==0 and card['camera_intersection'] is None)
        for key,v in s.items():
            if key=='all':
                require(all(card['summary'][key][k]==a for k,a in v.items()))
            else:
                require(digest(v)==digest(card['summary'][key]))
    else:
        del s['by_previous_surfaces']
    return dict(verdicts=digest(flags),receipts=digest(docs),summary=s)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope',choices=('pilot','full'))
    print(json.dumps(verify(parser.parse_args().scope=='full'),sort_keys=True))
