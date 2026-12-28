"""Recount the logged two-bin events without importing any benchmark, model or simulator code."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROSTER = '7fb64b1f351b12a13191c3d42066dfbe879042426e31251579ca313a244915cc'
PILOT = '4e380f022f8885eced670aba571742ed7d5e542cd2cf33473df527d33777eb07'


def digest(doc):
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def require(condition):
    if not condition:
        raise ValueError('incomplete or inconsistent sorting evidence')


def count(i,j,row):
    ticket = dict(index=i,key=j['key'],roster=ROSTER)
    d = row['physical']
    require(digest(ticket)==digest(row['ticket']) and digest(d)==row['replay'] and d['sim_us']==28_000_000)
    require(all(re.fullmatch('[a-f0-9]{64}',d[k]) for k in ('states','commands')))
    prefix,surface,x,y = j['scene'].split('--')
    require(prefix=='two-bins' and surface in ('coffee_table','floor') and j['goal']==('ap-br','ar-bp')[i%2])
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
    obj = side['by_body'][spare]
    require(set(side['by_body'])=={spare} and len(touches[spare])<=obj['contact_ticks']==side['contact_ticks']<=560)
    require(all(math.isfinite(obj[k]) and obj[k]>=0 for k in ('max_mm','max_deg')) and obj['max_deg']<=180)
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


def verify(full):
    plan = json.loads((HERE/'plan.json').read_bytes())
    docs = json.loads((HERE/'pilot.json').read_bytes())
    require(digest(plan)==ROSTER and len(docs)==4 and digest(docs)==PILOT)
    if full:
        tail = json.loads(gzip.decompress((HERE/'rest.json.gz').read_bytes()))
        require(len(tail)==116)
        docs.extend(tail)
    jobs = plan['jobs'][:len(docs)]
    flags = [count(i,j,d) for i,(j,d) in enumerate(zip(jobs,docs,strict=True))]
    ids = [i for i,f in enumerate(flags) if f['witnessed']]
    slots = [jobs[i]['slot'] for i in ids if i%2==0 and i+1 in ids]
    keep = [i for i,j in enumerate(jobs) if j['slot'] in slots]
    counts = Counter(tuple(jobs[i]['scene'].split('--')[2:]) for i in keep)
    totals = {k:sum(v[k] is True for v in flags) for k in flags[0] if k!='first_strict'}
    totals.update(n=len(docs),ever_strict=sum(v['first_strict'] is not None for v in flags),
                  witnessed_semantics=len({jobs[i]['semantic'] for i in ids}))
    if full:
        card = json.loads((HERE/'card.json').read_bytes())
        s = card['summary']
        require(digest(docs)==card['receipts'] and digest(flags)==card['verdicts'])
        require(s['accepted_slots']==slots and s['unconfirmed']==[i for i in range(120) if i not in ids])
        require(s['balanced_semantics']==len({jobs[i]['semantic'] for i in keep}) and
                s['both_surfaces']==sum(n==4 for n in counts.values()))
        require(all(s['all'][k]==v for k,v in totals.items()))
    return dict(verdicts=digest(flags),totals=totals,balanced_graphs=len(slots),both_surfaces=sum(n==4 for n in counts.values()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope',choices=('pilot','full'))
    print(json.dumps(verify(parser.parse_args().scope=='full'),sort_keys=True))
