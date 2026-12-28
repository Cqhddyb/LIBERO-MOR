"""Recount fixed last actions and actual choices; this is not a new policy rollout."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
import gzip
import json
from pathlib import Path

import forks179 as run
import freeze179 as frozen
from source179 import HERE, PLAN, SOURCE, encode, need, room, sha, skill, stream
from vla_diag_rua_rescue import Pair, Choice, Result, score_registered

PILOT = 'aa662a8d7feac074db264cbbfa6dd854e1f7c124a3baa86f74557700100f3781'
DEV = '99b305a6dca030c6c3fb5123d9aed6c7f26920b9e39d047d3ffe69ac9adbb200'
LEDGER = 'e43dce9706118ce2b050a52a7774dbd6262b6f8dc4583c0452c096a78555256c'


def marker(jobs,items,n,expected,path):
    proof = dict(schedule=run.PIN,count=n,sha256=sha(encode(items[:n])),
                 rows=[dict(key=j['key'],replay=item['replay'],receipt=sha(encode(item)))
                       for j,item in zip(jobs[:n],items[:n],strict=True)])
    need(expected==proof['sha256'] and encode(skill.read(HERE/path))==encode(proof),'milestone mismatch')


def extract(p):
    process = p['process']
    t = process['terminal']
    return Result(t['strict'],process['quality']['tolerant'],t['other_run3'])


def judgments(spec,items):
    jobs = spec['jobs']
    need(len(items)==len(jobs),'missing branch')
    marker(jobs,items,1,PILOT,'pilot.json')
    marker(jobs,items,16,DEV,'development.json')
    new = {j['key']:run.verify(j,r) for j,r in zip(jobs,items,strict=True)}
    lookup = {}
    motions = {}
    orig = frozen.records()
    fixed = {(x['motion']['physical']['commands'],x['motion']['physical']['states']) for x in room.FIXED.values()}
    for label,cell in spec['cells'].items():
        k,g = cell['motion'],cell['goal']
        if cell['origin']=='online':
            row = orig[cell['source']]['row']
            need(row['goal']==g,'reused the wrong goal')
            physical = row['physical']
        else:
            physical = new[k][g]
        if cell['origin']=='new':
            need((physical['commands'],physical['states']) not in fixed,'duplicate fixed trajectory')
        lookup[label] = physical
        need(motions.setdefault(k,stream(physical))==stream(physical),'motion depends on judgment')
    need(len(lookup)==160 and len({tuple(v) for v in motions.values()})==len(motions)==144,
         'duplicate or missing motion')
    return lookup


def choice(case,lookup):
    row = frozen.records()[case['index']]['row']
    observed = row['physical']
    options = {word:lookup[label] for word,label in case['actions'].items()}
    need(case['request']==row['key'] and case['goal']==row['goal'] and options[case['selected']]==observed,
         'factual choice changed')
    for v in options.values():
        need(all(v[k]==observed[k] for k in ('prefixes','changed','held','target_mask')) and
             v['grip_blocks'][:12]==observed['grip_blocks'][:12],'not the same opportunity')
    return Choice(extract(options['RETRY']),extract(options['RETRACT']),
                  'direct' if case['selected']=='RETRY' else 'delegate',extract(observed))


def split(spec,lookup,items,ids):
    registered,pairs,matched = [],[],[]
    reasons = Counter()
    for i in ids[::2]:
        a,b = spec['cases'][i:i+2]
        key = sha(encode([PLAN[i].key,PLAN[i+1].key]))
        need(not a['fault'] and b['fault'] and a['feedback']==b['feedback'] and
             all(a[k]==b[k] for k in ('goal','init','room')),'unmatched interruption')
        registered.append(key)
        pairs.append(Pair(key,a['feedback']=='eligible',choice(a,lookup),choice(b,lookup)))
        reasons[a['feedback']] += 1
        matched.append(i)
    panel = score_registered(registered,pairs)
    def subset(test):
        keys = [k for k,i in enumerate(matched) if test(i)]
        return score_registered([registered[k] for k in keys],[pairs[k] for k in keys]) if keys else None
    jobs = [it for j,it in zip(spec['jobs'],items,strict=True) if j['source']['index'] in ids]
    usage = [it['accounting'] for it in jobs if it['accounting'] is not None]
    cells = [spec['cells'][label] for i in ids for label in spec['cases'][i]['actions'].values()]
    n_direct = panel['scheduled']['all']['selected_direct']['n']
    counts = dict(requests=len(ids),starts=len({(PLAN[i].room,PLAN[i].init) for i in ids}),
                  histories=len({spec['cases'][i]['history'] for i in ids}),
                  motions=len({c['motion'] for c in cells}),labels=dict(Counter(c['origin'] for c in cells)),
                  new_suffixes=len(usage),rejudged=len(jobs)-len(usage),replays=len(jobs))
    need(counts['motions']==2*counts['histories'] and sum(counts['labels'].values())==2*len(ids),
         'incorrectly merged labels')
    costs = dict(ticks_per_choice=40,direct_ticks_by_request=dict(observed=n_direct*20,always_direct=20*len(ids),
                 always_delegate=0),new_suffix_wall_ns=sum(x['tail_ns'] for x in usage),
                 new_suffix_ticks=40*len(usage),new_direct_ticks=sum(20 for u in usage if u['grants'][2]['start']==260),
                 grants_checked=sum(len(u['grants']) for u in usage))
    result = dict(counts=counts,costs=costs,reasons=dict(reasons),release=panel,
                  by_room={room:subset(lambda i:PLAN[i].room==room) for room in skill.ROOMS},
                  by_update={k:subset(lambda i:PLAN[i].switch==flag) for k,flag in [('keep',False),('switch',True)]},
                  wrong_route=subset(lambda i:spec['cases'][i]['feedback']=='wrong_route'))
    return result,dict(registered=registered,pairs=[asdict(x) for x in pairs])


def recount(write=False,folder=None):
    spec,pin = frozen.checked()
    raw = gzip.decompress((HERE/'branches.json.gz').read_bytes())
    items = json.loads(raw)
    need(pin==run.PIN and raw==encode(items)+b'\n' and sha(raw)==LEDGER,'unregistered branch ledger')
    lookup = judgments(spec,items)
    old = frozen.parent.checked()
    report = dict(schema=spec['protocol'],source=SOURCE,plan=pin,ledger=LEDGER,policy_calls=0,new_agent_trials=0,
                  shards={str(s):sha(encode([items[k] for k in run.slots(s)])) for s in range(-2,4)})
    outputs = {}
    for name,ids in [('development',range(16)),('transfer',range(16,80))]:
        panel,outputs[name] = split(spec,lookup,items,ids)
        observed = panel['release']
        previous = old[name]
        need(previous['recovery']['appropriate_both']==observed['appropriate_both'] and
             previous['recovery']['eligible']==observed['eligible'],'changed hand-back eligibility')
        for arm in ('normal','interrupted','all'):
            measured = observed['scheduled'][arm]['results']['observed']
            need(all(previous[arm][m]==measured[m] for m in ('strict','tolerant')) and
                 previous[arm]['other_run3']==measured['other_run3']['n'],'changed factual result')
        report[name] = panel
    if write:
        run.live.save(HERE/'card.json',report)
    need(encode(report)==encode(skill.read(HERE/'card.json')),'changed report')
    if folder is not None:
        folder.mkdir()
        for name,doc in outputs.items():
            run.live.save(folder/(name+'.json'),doc)
    return report


def display(card):
    def fmt(x):
        return f"{x['n']}/{x['d']}" if x['d'] else 'NA'
    print('179 | 72 histories, 69 new tails and 6 rejudgments; no new agent trials')
    for name in ('development','transfer'):
        x = card[name]['release']
        g = x['scheduled']['all']
        print(name,'| strict (observed, force retry, force retract)',
              *[fmt(g['results'][k]['strict']) for k in ('observed','direct','delegate')],
              '| rescuable failures',fmt(g['switch_rescues_per_failure']),
              '| appropriate on both sides',fmt(x['appropriate_both']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path,help='new directory for registered pair data')
    args = ap.parse_args()
    display(recount(args.write,args.export))
