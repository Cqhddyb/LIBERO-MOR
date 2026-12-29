"""Offline timing audit for normalized 280 x 7 little-endian float32 OSC commands."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_precision as quality
from vla_diag_rua_followup import digest,need,read,valid

ARMS = ('continue','immediate','delayed')
SCHEMA = 'rua-grace-external-v1'


def trajectory(text):
    need(type(text) is str and re.fullmatch('[0-9a-f]{15680}',text),'expected 280 x 7 f32 bytes, lowercase hex')
    raw = bytes.fromhex(text)
    values = list(struct.iter_unpack('<7f',raw))
    need(all(math.isfinite(x) and abs(x)<=1 for row in values for x in row),'invalid OSC command')
    signs = ''.join('+' if r[6]>0 else '-' if r[6]<0 else '0' for r in values)
    hit = re.search(r'[+]{3}.*?[-]{3}',signs)
    return raw,None if hit is None else hit.end()


def return_tick(opened,mode):
    need(mode in ARMS,'unregistered timing')
    if opened is None or mode=='continue':
        return None
    t = opened+(20 if mode=='delayed' else 0)
    return t if t<280 else None


def hold(raw,t):
    if t is None:
        return raw
    return raw[:28*t]+(bytes(24)+raw[28*t-4:28*t])*(280-t)


def grant(opened,tick):
    return dict(opening=opened,skill=tick,direct=280-tick,stale_refused=True,
                event=dict(start=0,limit=280,end=tick,remaining=280-tick,reason='completed',returned=True,can_act=True))


def lock(doc):
    need(type(doc) is dict and set(doc)=={'schema','source','ticks','hz','rows'} and doc['schema']==SCHEMA
         and type(doc['source']) is str and doc['source'].strip() and type(doc['rows']) is list and doc['rows']
         and type(doc['ticks']) is type(doc['hz']) is int and (doc['ticks'],doc['hz'])==(280,20),'invalid roster')
    seen = set()
    for row in doc['rows']:
        need(set(row)=={'reset','goal','commands'} and all(map(valid,row.values())),'incomplete commitment')
        key = row['reset'],row['goal']
        need(key not in seen,'repeated request')
        seen.add(key)
    return digest(doc)


def record(rec,key,commands,host):
    need(set(rec)=={'request','applied','states','process','replay','host'} and rec['request']==key and
         rec['applied']==commands.hex() and digest(rec['host'])==digest(host),'action, role, grant or request mismatch')
    states = rec['states']
    need(type(states) is list and len(states)==280 and all(map(valid,states)),'state coverage')
    stamp = digest({k:rec[k] for k in ('request','applied','states','process')})
    need(rec['replay']==stamp,'missing or inconsistent replay')
    proc = rec['process']
    quality.events(proc)
    segments = []
    closed = False
    n = 0
    for tick,cmd in enumerate(struct.iter_unpack('<7f',commands),1):
        n = n+1 if (cmd[-1]<0 if closed else cmd[-1]>0) else 0
        if n==3:
            closed = not closed
            n = 0
            if closed:
                segments.append(tick)
    need(proc['close_segments']==segments,'close events do not match the applied stream')
    return proc


def check(roster,results,stamp):
    need(lock(roster)==stamp and set(results)=={'plan','rows'} and results['plan']==stamp and
         type(results['rows']) is list and len(results['rows'])==len(roster['rows']),'incomplete or unbound result')
    trials = []
    for item,row in zip(roster['rows'],results['rows'],strict=True):
        need(set(row)==set(ARMS),'expected three branches')
        base = row['continue']
        raw,opened = trajectory(base['applied'])
        need(hashlib.sha256(raw).hexdigest()==item['commands'],'changed original action stream')
        key = digest(item)
        procs = [record(base,key,raw,None)]
        for mode in ARMS[1:]:
            t = return_tick(opened,mode)
            rec = row[mode]
            if t is None:
                need(rec=={'reuse':base['replay']},'must reuse unchanged continuation')
                procs.append(procs[0])
                continue
            procs.append(record(rec,key,hold(raw,t),grant(opened,t)))
            need(rec['states'][:t]==base['states'][:t],'state changed before hand-back')
            for k in ('strict_first','grasp_first','goal_first','touch_first','relaxed_first'):
                x,y = (p['terminal'][k] for p in (procs[0],procs[-1]))
                need(x==y or all(s is None or s>t for s in (x,y)),'event before hand-back')
        need(all(set(p['stable_grips'])==set(procs[0]['stable_grips']) for p in procs),'target drift')
        trials.append((opened,*procs))
    return dict(source=roster['source'],plan=stamp,card=panel(trials))


def describe(events):
    followed = sum(h['followed'] for _,h in events)
    return dict(strict=sum(f['strict'] for f,h in events),low_impact=sum(f['tolerant'] for f,h in events),
                ever=sum(f['ever_strict'] for f,h in events),other_run3=sum(f['other_run3'] for f,h in events),
                lost=sum(h['endpoint_strict_loss'] is True for _,h in events),
                late=sum(f['ever_strict'] and not h['followed'] for f,h in events),
                held20=dict(n=sum(h['strict20'] is True for _,h in events),d=followed) if followed else None)


def compare(rows):
    events = [[quality.events(p) for p in values[1:]] for values in rows]
    summary = {k:describe([row[i] for row in events]) for i,k in enumerate(ARMS)}
    panels = {}
    for f in ('strict','tolerant'):
        hist = Counter(''.join(str(int(flags[f])) for flags,_ in row) for row in events)
        bits = {format(i,'03b'):hist[format(i,'03b')] for i in range(8)}
        changes = {}
        for i,k in enumerate(ARMS[:2]):
            changes[k] = dict(gained=sum(v for b,v in bits.items() if b[i]+b[2]=='01'),
                              lost=sum(v for b,v in bits.items() if b[i]+b[2]=='10'))
        panels[f] = dict(patterns=bits,delayed_vs=changes)
    return dict(n=len(rows),arms=summary,paired=panels)


def panel(trials):
    need(trials,'no trials')
    active = [r for r in trials if return_tick(r[0],'delayed') is not None]
    stops = [o+20 for o,*_ in active]
    total = sum(stops)
    outcomes = Counter()
    for o,a,b,c in active:
        first = c['terminal']['strict_first']
        when = 'never' if first is None else 'before_or_at_return' if first<=o+20 else 'after_return'
        outcomes[when+('_strict' if c['terminal']['strict'] else '_not_strict')] += 1
    return dict(all=compare(trials),changed=compare(active),no_opening=sum(r[0] is None for r in trials),
                at_limit=sum(r[0]==260 for r in trials),too_late=sum(r[0] is not None and r[0]>260 for r in trials),
                handback=dict(first=min(stops,default=None),last=max(stops,default=None),
                              skill_ticks=total,direct_ticks=280*len(active)-total,arrival=dict(outcomes)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('roster',type=Path)
    cli.add_argument('--records',type=Path)
    cli.add_argument('--pin')
    a = cli.parse_args()
    need((a.records is None)==(a.pin is None),'supply both --records and --pin, or neither')
    plan = read(a.roster)
    print(lock(plan) if a.pin is None else json.dumps(check(plan,read(a.records),a.pin),sort_keys=True,indent=2))
