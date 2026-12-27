"""Closed incident ledger, not an alternative leaderboard or a way to relax card145."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import card145 as c
import suffix145 as stop
from run145 import HERE,encode,need,read,save,sha

VERIFIED = 'cec10793e7e0d62257165a07f6252c572b0a15f05c5711a804417a4e039fec8e'
WARNINGS = (34,35,41)
ATTEMPTED = 42
COMPLETE = (*range(8),9)


def status(i):
    return 'not_dispatched' if i>=ATTEMPTED else 'physics_warning' if i in WARNINGS else 'verified'


def incidents(rows):
    a = stop.incident(rows[:34])
    b = stop.second_incident(a)
    need(a==read(HERE/'incident.json') and b==read(HERE/'incident35.json'),'wrong incident evidence')
    final = dict(previous=sha(encode(b)),slot=41,key='f8e12401966a3879c41545c76836e0a54064fe272e4fc97b07c8da3c1539ac0f',
        logs=['05fa6d835acece800ac4c30fa8802cc541e6720f795f8b9c0c0314bd4c1507a4',
              '44a49cc037c424bfd43788d27d7f6042b37f7783fcc0780a00c6d994519396e9'],
        fault='physics_warning_QACC',dof=0,simulator_display_s=4.896,episode_tick=None,
        model_outcome=None,replay=None,resubmit=False,untouched=list(range(42,48)))
    for i,item in zip(WARNINGS,(a,b,final),strict=True):
        need(i==item['slot'] and c.r.trial(i)[-1]==item['key'],'changed exception')
    return [a,b,final]


def describe(rows):
    need(sha(encode(rows))==VERIFIED and rows[:4]==c.pilot_rows(),'not the signed ordered receipts')
    events = incidents(rows)
    ids = [i for i in range(48) if status(i)=='verified']
    verified = {i:c.r.verify(i,row) for i,row in zip(ids,rows,strict=True)}
    need(all(r['exclusive'] for r in rows) and len(verified)==39,'profile or isolation drift')
    inventory = []
    for i in range(48):
        room,_,_,_,key = c.r.trial(i)
        inventory.append(dict(slot=i,group=i//4,room=room.scene.room,arm=c.ARMS[i%4],key=key,status=status(i),
                              receipt=sha(encode(verified[i])) if i in verified else None))
    full,groups = [],[]
    for k in range(12):
        block = [verified[i] for i in range(4*k,4*k+4) if i in verified]
        if len(block)<4:
            continue
        pin = c.r.quartet(k,block)
        a,b,ab,ba = [c.describe(row) for row in block]
        full.extend([a,b,ab,ba])
        p,q = [row['physical'] for row in block[2:]]
        groups.append(dict(group=k,room=a['room'],digest=pin,direction=a['direction'],
                           singles_retained=[x['outcome']['terminal'] for x in (a,b)],
                           ordered=[x['outcome']['requested_sequence'] for x in (ab,ba)],
                           first_chunk_changed=p['prefix']!=q['prefix'],stream_changed=p['commands']!=q['commands']))
    need(tuple(group['group'] for group in groups)==COMPLETE,'changed missingness')
    single = [item for i,item in enumerate(full) if i%4<2]
    dual = [item for i,item in enumerate(full) if i%4>=2]
    eligible = [x for x in groups if all(x['singles_retained'])]
    clocks = [row['online']['clock'] for row in rows]
    wall = sum(t['wall_ns'] for t in clocks)
    sim = len(rows)*c.r.N//20
    cost = dict(ticks=len(rows)*c.r.N,calls=sum(len(t['request_ns']) for t in clocks),sim_s=sim,
                wall_s=wall/1e9,wall_minus_sim_s=wall/1e9-sim,blocked_s=sum(sum(t['request_ns']) for t in clocks)/1e9)
    return dict(protocol='atlas-ordered-panel-stopped-v1',plan=sha(encode(c.r.locked())),registered=48,
                attempted=ATTEMPTED,primary_score=None,status_counts=dict(Counter(i['status'] for i in inventory)),
                inventory=inventory,incidents=events,verified_only_cost=cost,full_run_cost=None,
                verified_outside_complete_groups=[i for i in ids if i//4 not in COMPLETE],
                complete_groups_only=dict(groups=groups,rooms=dict(Counter(g['room'] for g in groups)),
                   single=c.tally(single),dual=c.tally(dual),by_arm={m:c.tally(full[i::4]) for i,m in enumerate(c.ARMS)},
                   order=dict(Counter(i['order'] for i in dual)),
                   reversal={k:sum(g[k] for g in groups) for k in ('first_chunk_changed','stream_changed')},
                   opportunities=dict(both_singles_retained=len(eligible),eligible_orders=2*len(eligible),
                     ordered_successes=sum(sum(x['ordered']) for x in eligible) if eligible else None)))


def publish(source):
    rows = read(source)
    report = describe(rows)
    # Keep the original pilot once, as a separate file.
    raw = encode(rows[4:])+b'\n'
    need(not any(x in raw for x in (b'/home/',b'/data/',b'http:',b'https:',b'\\',b'GPU-')),'private evidence')
    with (HERE/'verified.json.gz').open('xb') as f:
        f.write(gzip.compress(raw,mtime=0))
    save(HERE/'stopped.json',report)


def ledger():
    raw = gzip.decompress((HERE/'verified.json.gz').read_bytes())
    rows = json.loads(raw)
    need(encode(rows)+b'\n'==raw,'noncanonical evidence')
    return c.pilot_rows()+rows


def check():
    report = describe(ledger())
    need(encode(read(HERE/'stopped.json'))==encode(report),'changed report')
    return report


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--publish',type=Path)
    a = ap.parse_args()
    if a.publish:
        publish(a.publish)
    report = check()
    print('No full-panel score.',report['status_counts'],sha(encode(report)))
    print('Verified only:',report['verified_only_cost'])
    for k,v in report['complete_groups_only'].items():
        if k!='groups':
            print(k,v)
