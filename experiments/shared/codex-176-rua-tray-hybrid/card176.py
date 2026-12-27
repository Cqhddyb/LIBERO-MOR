"""Recount the live 8B panel against the 40 verified fixed routes, keeping the two splits separate."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path

import exam176 as host
from exam176 import HERE, PLAN, encode, live, model, need, room, sha, skill, write
import vla_diag_rua_skill_join as skills
import vla_diag_rua_destination_pair as paired
from vla_diag_rua_completion import completion, contrast, fraction

FROZEN = 'b027271d26f1e22369a229eebb769c4fba06a68b18369b1978695831f2b16f53'
PILOT = 'dd5e3fb1e3d187cb964030f61d1d4438fcf264a3a5483d83c6602fbf1f90ba47'
DEVELOPMENT = '348745c5c988cc2a90a0b407f71944c6dd273e738665e10f2d22bea6d50e20c7'
RECEIVERS = model.OPTIONS[1]


def milestone(records,count,path,pin):
    batch = records[:count]
    receipts = [dict(slot=i,key=c.key,replay=r['row']['replay'],receipt=sha(encode(r)),
                     fixed=room.FIXED[c.room,c.init,c.goal]['decision']['key'])
                for i,(c,r) in enumerate(zip(PLAN[:count],batch,strict=True))]
    expected = dict(frozen=FROZEN,records_sha256=pin,gates=sorted({r['gate'] for r in batch}),receipts=receipts)
    need(sha(encode(batch))==pin and encode(expected)==encode(skill.read(HERE/path)),'development receipt drift')


def validate(doc):
    need(set(doc)=={'protocol','frozen','records','gates'} and doc['protocol']==room.PROTOCOL and
         doc['frozen']==host.checked()==FROZEN,'protocol drift')
    records,gates = doc['records'],doc['gates']
    need(len(records)==len(PLAN)==80,'incomplete panel')
    milestone(records,4,'pilot.json',PILOT)
    milestone(records,16,'development.json',DEVELOPMENT)
    need(len(gates)==3 and set(gates)=={r['gate'] for r in records},'missing gate')
    signatures = set()
    for lo,hi in room.RANGES:
        key = records[lo]['gate']
        g = gates[key]
        need(all(r['gate']==key for r in records[lo:hi]) and sha(encode(g))==key,'session mismatch')
        host.verify_gate(g)
        signatures.add(encode([dict(q,reply=dict(q['reply'],ms=0.)) for q in g['checks']]))
    need(len(signatures)==1,'different synthetic responses across sessions')
    calls = set()
    for i,r in enumerate(records):
        need(set(r)=={'bases','control','gate','manifest','queries','room','row','trace','wall_ns'},'unknown fields')
        row = host.validate(i,r)
        need(r['manifest']['policy_id']=='atlas-tray-hybrid' and not r['trace']['official_score_claimed'],
             'wrong policy worker')
        for m in r['trace']['model_usage']['by_source']['gateway']:
            calls.add((row['key'],m['call_id']))
        if i%4==3:
            host.prefix_checks(records[i-3:i+1])
    need(len(calls)==320 and len({r['trace']['manifest_sha256'] for r in records})==1,'calls or worker changed')


@lru_cache(None)
def site(name,i):
    proof = room.PROOF[name]
    menu = [room.FIXED[name,i,g]['decision'] for g in skill.GOALS]
    return sha(encode([name,i,proof['cpu'][i][0]['end'],proof['captures'][i],menu,live.pc.VERSION,280,20]))


def strict(r):
    return r['row']['physical']['process']['terminal']['strict']


def event(r):
    return strict(r),live.words(r['row'])[3]


def words(r):
    return [q['reply']['choice'] for q in r['queries']]


def target(r):
    g = r['row']['goal']
    return model.OPTIONS[0]['ab'.index(g[0])],RECEIVERS['pr'.index(g[1])]


def routed(r):
    return tuple(words(r)[:2])==target(r)


def join(r,agent):
    row = r['row']
    name,i,g = r['room'],row['init'],row['goal']
    fixed = room.FIXED[name,i,g]['motion']['physical']
    p = row['physical'] if agent else fixed
    prefix = p['prefixes']['140'] if agent else p['prefix']
    args = (site(name,i),*target(r),sha(encode(prefix)),sha(encode([p['commands'],p['states']])),
            p['process']['terminal']['strict'])
    if not agent:
        return skills.Control(*args)
    pick,dest,action,_ = words(r)
    same = not row['fault'] and action=='RETRACT' and 'INVALID' not in (pick,dest)
    return skills.Attempt(*args,row['key'],None if pick=='INVALID' else pick,None if dest=='INVALID' else dest,
                          row['fault'],same)


def timing(items):
    cost = host.old.parent.clocks(items)
    total = sum(r['wall_ns'] for r in items)
    waits = sum(d['wait_ns'] for r in items for d in r['row']['online']['decisions'])
    calls = [q for r in items for q in r['queries']]
    cost.update(through_declaration_wall_ns=total,through_declaration_wait_ns=waits,
                wall_minus_sim_ns=total-14_000_000_000*len(items),
                model_local_wall_s=round(math.fsum(q['reply']['ms'] for q in calls)/1000,6),
                sensor_requests=sum(r['control']['requests'] for r in items),
                sensor_captures=sum(r['control']['captures'] for r in items))
    need(cost['sensor_captures']==cost['sensor_requests']==8*len(items) and
         cost['control_steps']==280*len(items) and cost['model_calls']==4*len(items) and
         math.isclose(waits/1e9,cost['control_blocked_s']+cost['declaration_blocked_s'],abs_tol=1e-6) and
         0<cost['model_local_wall_s']<=waits/1e9<total/1e9,'missing or double-charged time')
    return cost


def placement(r):
    row = r['row']
    ds = row['online']['decisions']
    obj,dest = target(r)
    context = sha(encode([site(r['room'],row['init']),obj,row['fault'],r['queries'][0]['meta']]))
    prefix = sha(encode([row['physical']['prefixes']['140'],r['queries'][0]['reply']['query'],
                         ds[1]['rgb'],ds[1]['opening']]))
    return paired.Placement(row['key'],context,prefix,row['switch'],dest,routed(r),*event(r))


def reason(normal,blocked):
    a,b = normal['row'],blocked['row']
    need(normal['room']==blocked['room'] and all(a[k]==b[k] for k in ('goal','init','switch')) and
         a['fault'] is False and b['fault'] is True,'not a normal/interrupted pair')
    p,q = a['physical'],b['physical']
    if live.paired([a,b],1,220)['matched']!=1:
        return 'different_prefix'
    if not (routed(normal) and routed(blocked)):
        return 'wrong_route'
    if q['changed']!=list(range(221,241)) or p['changed']:
        return 'intervention_missing'
    if p['held'] or p['target_mask']!=0:
        return 'normal_not_clear'
    if q['target_mask']!=3:
        return 'target_not_held'
    return 'eligible'


def recovery(items):
    counts = Counter()
    choices = Counter()
    for a,b in zip(items[::2],items[1::2],strict=True):
        why = reason(a,b)
        counts[why] += 1
        if why!='eligible':
            continue
        left,right = words(a)[2],words(b)[2]
        choices[left+' / '+right] += 1
        counts['normal_retries'] += left=='RETRY'
        counts['fault_retries'] += right=='RETRY'
        counts['retry_strict'] += right=='RETRY' and strict(b)
    n = counts['eligible']
    excluded = {k:v for k,v in counts.items() if k not in ('eligible','normal_retries','fault_retries','retry_strict')}
    need(n+sum(excluded.values())==len(items)//2 and n==sum(choices.values()),'missing pair')
    return dict(eligible=fraction(n,len(items)//2),excluded=excluded,actions=dict(choices),
                appropriate_both=fraction(choices['RETRACT / RETRY'],n),
                normal_retries=fraction(counts['normal_retries'],n),fault_retries=fraction(counts['fault_retries'],n),
                strict_after_retry=fraction(counts['retry_strict'],counts['fault_retries']))


def group(items):
    rows = [r['row'] for r in items]
    n = len(rows)
    c = live.count(rows)
    q = [r['physical']['process']['quality'] for r in rows]
    t = [r['physical']['process']['terminal'] for r in rows]
    for x in t:
        first = x['strict_first']
        need((first is None or type(first) is int and 10<=first<=280) and
             (not x['strict'] or first is not None) and x['followed'] is (first is not None and first+20<=280) and
             (type(x['strict20']) is bool if x['followed'] else x['strict20'] is None) and
             x['endpoint_strict_loss'] is ((not x['strict']) if first is not None else None),'bad survival window')
    losses = [x['endpoint_strict_loss'] for x in t if x['endpoint_strict_loss'] is not None]
    need(c['strict']+sum(losses)==len(losses) and c['both_correct']==sum(map(routed,items)),
         'inconsistent completion or route')
    return dict(requests=n,pick=fraction(c['correct_pick'],n),destination=fraction(c['correct_destination'],n),
                routed=fraction(c['both_correct'],n),strict=fraction(c['strict'],n),tolerant=fraction(c['tolerant'],n),
                strict20=fraction(c['strict20'],c['strict20_defined']),lost_by_end=fraction(sum(losses),len(losses)),
                process={k:sum(v[k] for v in q) for k in ('first_pass','non_first_pass','with_regrasp',
                         'with_extra_close','with_light_contact')},other_run3=c['other_run3'],
                actual_direct=sum(r['control']['direct'] is not None for r in items),
                invalid_actions=sum(words(r)[:3].count('INVALID') for r in items),
                reporting=completion(map(event,items)))


def breakdown(items):
    return dict(all=group(items),normal=group(items[::2]),interrupted=group(items[1::2]),recovery=recovery(items))


def panel(items):
    rows = [x['row'] for x in items]
    keys = [r['key'] for r in rows]
    grants = [g for r in items for g in r['control']['grants']]
    comparison = {}
    for k,subset in [('normal',items[::2]),('interrupted',items[1::2])]:
        comparison[k] = skills.compare([join(r,False) for r in subset],[join(r,True) for r in subset])
    def split(partitions):
        need(sum(len(v) for v in partitions.values())==len(items),'incomplete split')
        return {name:breakdown(v) for name,v in partitions.items()}
    by_room = split({s:[r for r in items if r['room']==s] for s in skill.ROOMS})
    by_task = split({g:[r for r in items if r['row']['goal']==g] for g in skill.GOALS})
    by_update = split({k:[r for r in items if r['row']['switch'] is flag]
                       for k,flag in [('keep',False),('switch',True)]})
    return dict(starts=len({(r['room'],r['row']['init']) for r in items}),**breakdown(items),
                grants=len(grants),returned=sum(g['returned'] for g in grants),
                actionable_returns=sum(g['can_act'] for g in grants),clock=timing(items),
                fixed=comparison,by_room=by_room,by_task=by_task,by_update=by_update,
                update_pairs=live.paired(rows,2,140),release_prefixes=live.paired(rows,1,220)['matched'],
                destination_reporting=paired.compare(keys,map(placement,items),RECEIVERS),
                interruption_reporting=contrast((event(a),event(b)) for a,b in zip(items[::2],items[1::2],strict=True)))


def summary(doc):
    validate(doc)
    items = doc['records']
    return dict(protocol=room.PROTOCOL,frozen=FROZEN,ledger=sha(encode(doc)+b'\n'),policy=room.sim.PIN,
                registered=80,replays=80,calls=320,controls=list(room.CONTROLS),unique_controls=40,
                scene_graphs=2,pace=False,official_aspire=False,free_trajectory=False,
                development=panel(items[:16]),transfer=panel(items[16:]))


def export(root):
    doc = host.load(root)
    data = encode(doc)+b'\n'
    need(not any(x in data for x in (b'/data/',b'/home/',b'\\',b'http:',b'https:',b'base64')),'private values')
    card = summary(doc)
    need(not (HERE/'card.json').exists(),'already exported')
    with (HERE/'episodes.json.gz').open('xb') as out:
        out.write(gzip.compress(data,mtime=0))
    write(HERE/'card.json',card)


def checked():
    data = gzip.decompress((HERE/'episodes.json.gz').read_bytes())
    doc = json.loads(data)
    card = summary(doc)
    need(card['ledger']==sha(data) and encode(card)==encode(skill.read(HERE/'card.json')),'ledger or card drift')
    return card


def display(card):
    def fmt(r):
        return str(r['n'])+'/'+str(r['d']) if r['d'] else 'NA'
    print('176 | kitchen and study, 80 live episodes, 320 decisions, 40 separate fixed controls')
    for name in ('development','transfer'):
        p = card[name]
        print(name,'| normal strict',fmt(p['normal']['strict']),'| interrupted',fmt(p['interrupted']['strict']),
              '| appropriate on both sides',fmt(p['recovery']['appropriate_both']),
              '| DONE given strict',fmt(p['all']['reporting']['done_if_positive']),
              '| returns',str(p['returned'])+'/'+str(p['grants']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        export(args.export)
    display(checked())
