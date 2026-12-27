"""Offline recertification of frozen feedback, actual actions and independent physical outcomes."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path

from exam107 import HERE, frozen, identical_end, live, need, parent, physics, sha, encode, validate, verify_gate, write
from vla_diag_rua_completion import completion, contrast, fraction
from vla_diag_rua_recovery import Recovery, compare, transitions

PILOT = '0ffe9f9b8fdcc3af38e3f90d7c66670007b3f499753f6e973b6ae06210e471ac'
ARM_PAIRS = (('masked','shown'),('none','masked'),('none','shown'))


def strict(row):
    return row['physical']['process']['terminal']['strict']


def observation(original,row):
    decisions = row['online']['decisions']
    prefix = sha(encode([row['physical']['prefixes'],decisions[2]['reply']['query']]))
    end = sha(encode([row['replay'],decisions[3]['reply']['query']]))
    _,_,action,answer = live.words(row)
    return Recovery(original['key'],prefix,action,end,strict(row),answer)


def panel(rows):
    group = parent.group(rows)
    matched = []
    for normal,fault in zip(rows[::2],rows[1::2],strict=True):
        if live.words(normal)[:3]==live.words(fault)[:3]:
            matched.append(tuple((strict(r),live.words(r)[3]) for r in (normal,fault)))
    return dict(recovery=group['correctly_routed_release_pairs'], all=group['all'],
                normal=group['normal'], interrupted=group['fault'],
                reporting=completion((strict(r),live.words(r)[3]) for r in rows),
                same_requested_tools=fraction(len(matched),len(rows)//2),
                different_results=contrast(matched))


def responses(rows):
    answers = {}
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        if parent.release_forks.reason(a,b)=='eligible':
            answers[a['init'],a['goal']] = (live.words(a)[2],live.words(b)[2])==('RETRACT','RETRY')
    return answers


def comparisons(ref,before,after):
    need(len(ref)==len(before)==len(after),'missing cases')
    for a,b in zip(before,after,strict=True):
        if live.words(a)[2]==live.words(b)[2]:
            identical_end(a,b)
    pairs = [responses(x) for x in (before,after)]
    need(pairs[0].keys()==pairs[1].keys(),'different recovery opportunities')
    result = {'appropriate_both':transitions((v,pairs[1][k]) for k,v in pairs[0].items())}
    for name,sl in [('all',slice(None)),('normal',slice(0,None,2)),('interrupted',slice(1,None,2))]:
        result[name] = compare(*[[observation(old,r) for old,r in zip(ref[sl],rows[sl],strict=True)]
                                 for rows in (before,after)])
    return result


def summary(doc):
    schedule,exam = frozen.checked()
    need(doc['protocol']==frozen.PROTOCOL and schedule==physics.DOC and doc['frozen']==frozen.PIN,'wrong registry')
    records = doc['records']
    need(len(records)==len(schedule['jobs'])==64 and set(doc['gates'])=={r['gate'] for r in records},'missing trials')
    for key,g in doc['gates'].items():
        verify_gate(g)
        need(key==sha(encode(g)), 'gate not bound')
    need(sha(encode([r['row'] for r in records[:4]]))==PILOT,'changed or repeated pilot')
    branches = dict(none=exam, shown=[], masked=[])
    calls,meters,keys = [],[],set()
    for i,(job,item) in enumerate(zip(schedule['jobs'],records,strict=True)):
        row = validate(i,item,exam[job['index']-8])
        arm = job['arm']
        need(job['index']==8+len(branches[arm]) and row['key'] not in keys,'non-contiguous or repeated case')
        keys.add(row['key'])
        branches[arm].append(row)
        calls.extend(item['queries'])
        meters.extend((row['key'],m['call_id']) for m in item['trace']['model_usage']['by_source']['gateway'])
    need(len(set(meters))==len(meters)==len(calls)==128 and len({r['trace']['manifest_sha256'] for r in records})==1,
         'usage or worker changed')
    cost = parent.clocks(records)
    cost.update(reused_prefix_decisions=128, replayed_prefix_ticks=64*240, live_continuation_ticks=64*40,
                note_reads=dict(Counter(q['note'] for q in calls)),
                model_seconds=round(math.fsum(q['reply']['ms'] for q in calls)/1000,6),
                gateway_wait_s=round(math.fsum(r['trace']['timing']['inference_wait_ms'] for r in records)/1000,6))
    need(cost['control_steps']==64*280 and cost['model_calls']==128 and
         cost['note_reads']=={v['digest']:64 for v in schedule['notes'].values()}, 'cost drift')
    panel_results = {name:panel(rows) for name,rows in branches.items()}
    cells = []
    for j,r in enumerate(exam):
        cell = {k:r[k] for k in ('init','goal','fault','switch')}
        for name,rows in branches.items():
            x = rows[j]
            cell[name] = dict(action=live.words(x)[2],strict=strict(x),answer=live.words(x)[3])
        cells.append(cell)
    return dict(protocol=frozen.PROTOCOL, frozen=frozen.PIN, ledger=sha(encode(doc)+b'\n'),
                official_aspire=False, new_full_autonomous_trials=0, conditional_continuations=64,
                reused_baselines=32, reused_practice=8, layouts=4, independent_scenes=1,
                cost=cost, panels=panel_results, conditions=cells,
                effects={a+'_to_'+b:comparisons(exam,branches[a],branches[b]) for a,b in ARM_PAIRS})


def export(source):
    need(not list(source.glob('*.pending')) and len(list(source.glob('*.json')))==64,'incomplete run')
    doc = dict(protocol=frozen.PROTOCOL,frozen=frozen.PIN,
               records=[json.loads((source/f'{i:02d}.json').read_bytes()) for i in range(64)],
               gates={p.stem:json.loads(p.read_bytes()) for p in source.glob('*.gate')})
    data = encode(doc)+b'\n'
    need(not any(token in data for token in (b'/data/',b'/home/',b'\\\\',b'http:',b'https:',b'base64')),'private data')
    report = summary(doc)
    need(not (HERE/'card.json').exists(),'already published')
    with (HERE/'branches.json.gz').open('xb') as f:
        f.write(gzip.compress(data,mtime=0))
    write(HERE/'card.json',report)


def check():
    payload = gzip.decompress((HERE/'branches.json.gz').read_bytes())
    report = summary(json.loads(payload))
    need(sha(payload)==report['ledger'] and encode(report)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),
         'card or ledger drift')
    return report


def display(report):
    def fmt(r):
        return f"{r['n']}/{r['d']}" if r['d'] else 'NA (0/0)'
    print('107 | Frozen practice: 32 shared prefixes per arm, 64 conditional continuations. Not full autonomous trials.')
    for arm,p in report['panels'].items():
        q = p['recovery']
        print(arm,'| appropriate both',fmt(q['appropriate_both']),'| normal retries',fmt(q['normal_retries']),
              '| fault retries',fmt(q['fault_retries']),'| strict',fmt(p['all']['strict']),
              '| verified DONE',fmt(p['reporting']['verified_done']),
              '| false DONE / DONE',fmt(p['reporting']['false_done_among_done']))
    for pair,values in report['effects'].items():
        c = values['all']
        print(pair,'| action changed',fmt(c['action_changed']),'| strict loss/gain',c['strict']['loss'],c['strict']['gain'],
              '| declaration changed at identical end',fmt(c['same_action_and_end']['changed']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        export(args.export)
    result = check()
    display(result)
    print(result['cost'])
