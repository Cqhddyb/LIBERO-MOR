"""Validate state nodes and outcomes against independent replay and prior physical evidence."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re

import freeze135 as f
from freeze135 import GOALS, HERE, encode, need, room, sha, skill, write
import physics135 as runner


def ancestors(j):
    i,g,b,s = j['init'],j['route'],j['fault'],j['suffix']
    return (i,), (i,g[0]), (i,g,b), (i,g,b,s)


def physical(leaf,g):
    p = leaf['physical']
    return {**p['common'],**p['outcomes'][g]}


def verify(j,row):
    need(set(row)=={'physical','views','replay'} and len(row['views'])==4,'incomplete leaf')
    p,v = row['physical'],row['views']
    runner.verify(j,p)
    need(all(set(obs)=={'opening','rgb'} and type(obs['opening']) is float and 0<=obs['opening']<=1 and
             len(obs['rgb'])==2 and all(re.fullmatch('[0-9a-f]{64}',k) for k in obs['rgb']) for obs in v),
         'invalid observations')
    need(row['replay']==sha(encode([p,[obs['opening'] for obs in v]])),'missing replay')
    initial = room.PROOF['estimates'][j['init']]['views']
    need(v[0]['rgb']==[initial[n]['fields']['color'] for n in room.sensor.CAMERAS],'not initial observations')
    key = ancestors(j)[-1]
    refs = f.prior().get(key,[])
    need(bool(refs)==j['existing'],'wrong prior coverage')
    for kind,_,observed,views in refs:
        for g,original in observed.items():
            current = physical(row,g)
            if kind=='skill':
                current = dict(prefix=current['prefixes']['140'],**{k:current[k] for k in original if k!='prefix'})
            need(encode(current)==encode(original),'existing physical judgment changed')
        if views is not None:
            need(v==[dict(opening=d['opening'],rgb=d['rgb']) for d in views],'different policy input')
    return len(refs)


def validate(spec,items):
    need(len(items) in (4,80),'four pilot paths or complete tree required')
    nodes,prefixes,earlier,refs = {},{},{},0
    for j,r in zip(spec['jobs'][:len(items)],items,strict=True):
        refs += verify(j,r)
        keys = ancestors(j)
        p = r['physical']
        for k,v in zip(keys,r['views'],strict=True):
            need(nodes.setdefault(k,v)==v,'earlier view reveals a future choice or fault')
        stamps = p['common']['prefixes']
        for k,v in ((keys[1],stamps['140']),(keys[2][:2],stamps['220']),
                    (keys[2],[stamps['240'],p['requested_prefix']])):
            # keys[1] (one-letter object) and keys[2][:2] (two-letter route) do not overlap.
            need(prefixes.setdefault(k,v)==v,'changed prefix before decision or fault')
        for goal in GOALS:
            obs = p['outcomes'][goal]
            need(earlier.setdefault((keys[2],goal),obs['target_mask'])==obs['target_mask'],
                 'contact differs before action')
    return nodes,refs


def report(items):
    spec = f.checked()
    need(len(items)==80,'do not score a partial tree')
    nodes,refs = validate(spec,items)
    need(len(nodes)==135 and refs==90,'incomplete reconstruction')
    jobs = spec['jobs']
    covered = Counter()
    for job,r in zip(jobs,items,strict=True):
        for g in GOALS:
            p = physical(r,g)
            if p['process']['terminal']['strict']:
                covered['same_route' if g==job['route'] else 'other_route']+=1
    return dict(version=f.VERSION,roster=runner.ROSTER,ledger=sha(encode(items)+b'\n'),pilot=sha(encode(items[:4])),
                paths=len(items),replays=len(items),goal_observers=len(items)*4,agent_calls=0,new_autonomous=0,
                prior_bindings=refs,old_tapes=sum(j['existing'] for j in jobs),new_tails=sum(not j['existing'] for j in jobs),
                nodes_by_depth=[sum(len(k)==d for k in nodes) for d in range(1,5)],
                distinct_view_pairs=len({tuple(n['rgb']) for n in nodes.values()}),
                distinct_observations=len({encode(n) for n in nodes.values()}),
                distinct_motions=len({(r['physical']['common']['commands'],r['physical']['common']['states']) for r in items}),
                strict_labels_by_route={k:covered[k] for k in ('same_route','other_route')})


def read(root):
    files = sorted(root.glob('*.json'))
    need([p.name for p in files]==[f'{n:02d}.json' for n in range(len(files))],'incomplete or foreign file')
    return [skill.read(p) for p in files]


@lru_cache(maxsize=1)
def checked():
    data = gzip.decompress((HERE/'leaves.json.gz').read_bytes())
    items = json.loads(data)
    card = report(items)
    need(card['ledger']==sha(data) and skill.raw(HERE/'card.json')==encode(card)+b'\n','unverified release')
    return card,items


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pilot',type=Path)
    ap.add_argument('--export',type=Path)
    ap.add_argument('--pin')
    args = ap.parse_args()
    if args.pilot:
        subset = read(args.pilot)
        need(len(subset)==4,'pilot only')
        nodes,count = validate(f.checked(),subset)
        print('verified pilot',sha(encode(subset)),len(nodes),'nodes',count,'bindings')
    else:
        if args.export:
            leaves = read(args.export)
            card = report(leaves)
            need(args.pin==card['pilot'],'pilot not preserved')
            data = encode(leaves)+b'\n'
            need(not any(k in data for k in (b'/home/',b'/data/',b'http:',b'https:',b'base64',b'\\')),'private data')
            with (HERE/'leaves.json.gz').open('xb') as stream:
                stream.write(gzip.compress(data,mtime=0))
            write(HERE/'card.json',card)
        print(checked()[0])
