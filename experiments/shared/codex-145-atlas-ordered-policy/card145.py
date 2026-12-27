"""Paired, non-independent fixture evidence. Refuse a full score if a quartet is missing."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import run145 as r
from run145 import HERE,encode,need,read,sha

ARMS = ('drawer','stove','drawer_then_stove','stove_then_drawer')


def describe(row):
    i = row['slot']
    s,pair,actions,_,_ = r.trial(i)
    p = row['physical']['score']
    task,contact = p['task'],p['contacts']
    hits = task['first_stable']
    moving = (*r.art.LEVELS,'knob')
    bodies = [moving[r.art.axis(op)] for op in actions]
    return dict(room=s.scene.room,direction=pair[0].split('_')[0],arm=ARMS[i%4],order=task['order'],
        outcome=dict(terminal=task['terminal'],requested_sequence=task['requested_sequence'],
            lost=task['held_then_lost'],any_stable=any(t is not None for t in hits.values()),
            all_stable_separately=all(t is not None for t in hits.values()),
            touched_requested=any(contact[b]['ticks']>0 for b in bodies),
            touched_all_requested=all(contact[b]['ticks']>0 for b in bodies),
            unrequested_excursion=bool(task['disturbed']),bystander_contact=contact['bystander']['ticks']>0,
            bystander_run3=contact['bystander']['longest']>=3,bystander_nonminimal=not p['bystander_minimal']))


def tally(items):
    return dict(n=len(items),**{event:sum(item['outcome'][event] for item in items) for event in items[0]['outcome']})


def summarize(groups,*,pilot=False):
    count = 1 if pilot else 12
    need(len(groups)==count,'incomplete groups; no overall score')
    pins = [r.quartet(k,rows) for k,rows in enumerate(groups)]
    rows = [row for group in groups for row in group]
    need(len({row['physical']['key'] for row in rows})==4*count,'duplicate episode')
    details = [describe(row) for row in rows]
    singles = [item for i,item in enumerate(details) if i%4<2]
    dual = [item for i,item in enumerate(details) if i%4>=2]
    pairs = []
    for k,group in enumerate(groups):
        a,b,ab,ba = details[k*4:k*4+4]
        p,q = [row['physical'] for row in group[2:]]
        pairs.append(dict(group=k,room=a['room'],drawer=r.trial(4*k)[1][0],stove=r.trial(4*k)[1][1],
            singles_retained=[x['outcome']['terminal'] for x in (a,b)],
            dual_retained=[x['outcome']['terminal'] for x in (ab,ba)],
            ordered=[x['outcome']['requested_sequence'] for x in (ab,ba)],
            first_chunk_changed=p['prefix']!=q['prefix'],stream_changed=p['commands']!=q['commands']))
    opportunities = [p for p in pairs if all(p['singles_retained'])]
    order = Counter(item['order'] for item in dual)
    need(sum(order.values())==len(dual) and set(order)<=set(('missing','simultaneous','in_order','reversed')),
         'incomplete order diagnostic')
    clocks = [row['online']['clock'] for row in rows]
    blocked_ns = sum(sum(t['request_ns']) for t in clocks)
    wall_ns = sum(t['wall_ns'] for t in clocks)
    sim_s = r.N*len(rows)//20
    timing = dict(ticks=r.N*len(rows),sim_s=sim_s,calls=sum(len(t['request_ns']) for t in clocks),
                  wall_s=wall_ns/1e9,blocked_s=blocked_ns/1e9,wall_minus_sim_s=(wall_ns-sim_s*10**9)/1e9,
                  boundary_exclusive=sum(row['exclusive'] for row in rows))
    return dict(version=r.VERSION,pilot_only=pilot,plan=sha(encode(r.locked())),profile=r.PROFILE,
        admission=r.GATE,quartets=pins,episodes=len(rows),distinct_operations=len({r.trial(i)[2] for i in range(len(rows))}),
        single=tally(singles),dual=tally(dual),by_arm={arm:tally(details[i::4]) for i,arm in enumerate(ARMS)},
        by_direction={key:{arm:tally([v for v in details if v['direction']==key and v['arm']==arm]) for arm in ARMS}
                      for key in sorted({v['direction'] for v in details})},
        order={key:order[key] for key in ('missing','simultaneous','in_order','reversed')},
        reversed_instructions=dict(first_chunk_changed=sum(p['first_chunk_changed'] for p in pairs),
                                   stream_changed=sum(p['stream_changed'] for p in pairs)),
        both_singles_retained=dict(groups=len(opportunities),eligible_orders=2*len(opportunities),
            ordered_successes=sum(sum(p['ordered']) for p in opportunities) if opportunities else None),
        clocks=timing,pairs=pairs)


def pilot_rows():
    rows = read(HERE/'pilot.json')
    need(r.quartet(0,rows)==PILOT,'changed pilot')
    return rows


def publish(root):
    need({q.name for q in root.glob('*.json')}=={f'group-{k}.json' for k in range(1,12)},'missing or duplicate shards')
    rest = [read(root/f'group-{k}.json') for k in range(1,12)]
    card = summarize([pilot_rows(),*rest])
    raw = encode(rest)+b'\n'
    need(not any(x in raw for x in (b'/home/',b'/data/',b'http:',b'https:',b'\\',b'GPU-')),'unpublishable path')
    with (HERE/'groups.json.gz').open('xb') as f:
        f.write(gzip.compress(raw,mtime=0))
    r.save(HERE/'card.json',card)


def check():
    raw = gzip.decompress((HERE/'groups.json.gz').read_bytes())
    extra = json.loads(raw)
    need(encode(extra)+b'\n'==raw,'noncanonical groups')
    report = summarize([pilot_rows(),*extra])
    need(encode(report)==encode(read(HERE/'card.json')),'card mismatch')
    return report


PILOT = 'a4f9f87b3262e0863ffbbd95a7ecfd9d0e6a6a7d8dc7d87c281aa90dfa07befa'


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--publish',type=Path)
    args = ap.parse_args()
    if args.publish:
        publish(args.publish)
    c = summarize([pilot_rows()],pilot=True) if args.pilot else check()
    print('pilot only' if args.pilot else 'full',c['episodes'],'episodes',c['clocks'])
    for k in ('single','dual','order','both_singles_retained'):
        print(k,c[k])
