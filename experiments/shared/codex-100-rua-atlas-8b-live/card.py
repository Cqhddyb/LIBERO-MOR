"""Offline validation of 8B online trials and the matched 031 baseline. No GPU or model."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path
from statistics import median

from online import HERE, PROTOCOL, PLAN, PIN, encode, live, need, sha, validate, validate_gate, write
import release_forks

PANELS = {'development':range(8), 'other_starts':range(8,40)}


def rate(n,d):
    need(type(n) is int and type(d) is int and 0<=n<=d,'bad denominator')
    return dict(n=n,d=d,rate=n/d if d else None)


def verify(part, doc):
    need(doc['protocol']==PROTOCOL and doc['part']==part and len(doc['records'])==len(PANELS[part]),'wrong roster')
    for key,info in doc['gates'].items():
        validate_gate(info)
        need(sha(encode(info))==key, 'different deployment gate')
    seen = set()
    rows = []
    for i,item in zip(PANELS[part],doc['records'],strict=True):
        need(item['gate'] in doc['gates'],'inference session not present')
        row = validate(i,item)
        for meter in item['trace']['model_usage']['by_source']['gateway']:
            key = row['key'],meter['call_id']
            need(key not in seen, 'duplicate call')
            seen.add(key)
        rows.append(row)
    need(len(seen)==4*len(rows), 'call count drift')
    return rows


def export(part, source):
    records = []
    gates = {}
    for i in PANELS[part]:
        need(not (source/f'{i:02d}.pending').exists(), 'unacknowledged attempt')
        item = json.loads((source/f'{i:02d}.json').read_bytes())
        records.append(item)
        key = item['gate']
        gates[key] = json.loads((source/(key+'.gate')).read_bytes())
    doc = dict(protocol=PROTOCOL,part=part,records=records,gates=gates)
    verify(part,doc)
    with (HERE/(part+'.json.gz')).open('xb') as out:
        out.write(gzip.compress(encode(doc)+b'\n',mtime=0))


def metrics(rows):
    c = live.count(rows)
    n = c['n']
    terminal = [r['physical']['process']['terminal'] for r in rows]
    legal = [live.words(r)[3] for r in rows]
    failed = legal.count('FAILED')
    return dict(trials=n, correct_pick=rate(c['correct_pick'],n), destination=rate(c['correct_destination'],n),
                both_routed=rate(c['both_correct'],n), strict=rate(c['strict'],n), tolerant=rate(c['tolerant'],n),
                strict20=rate(c['strict20'],c['strict20_defined']),relaxed=rate(sum(v['relaxed'] for v in terminal),n),
                other_run3=rate(c['other_run3'],n),retry=rate(c['retry'],n),injected=c['injected'],
                held_after_interruption=rate(c['injected_and_target_held'],c['injected']),
                retry_when_target_held=rate(c['retry_if_injected_held'],c['injected_and_target_held']),
                retry_strict_when_target_held=rate(c['retry_strict_if_injected_held'],c['injected_and_target_held']),
                release_words=dict(Counter(live.words(r)[2] for r in rows)),
                invalid_actions=sum(live.words(r)[:3].count('INVALID') for r in rows),
                declaration=dict(done=c['done'], failed=failed, invalid=c['invalid_declaration'],
                                 done_and_strict=rate(c['done_strict'],n),false_done_among_done=rate(c['false_done'],c['done']),
                                 done_among_non_strict=rate(c['false_done'],n-c['strict']),
                                 failed_among_strict=rate(c['missed_done'],c['strict'])))


def responses(rows):
    # Only compare responses after matching command/state & observation history,
    # and confirming both the physical intervention and correct earlier routing.
    eligible,excluded = [],Counter()
    for normal,fault in zip(rows[::2],rows[1::2],strict=True):
        reason = release_forks.reason(normal,fault)
        if reason!='eligible':
            excluded[reason]+=1
            continue
        a,b = live.words(normal)[2],live.words(fault)[2]
        eligible.append(dict(init=normal['init'],goal=normal['goal'],normal=a,fault=b,
            retry_succeeded=b=='RETRY' and fault['physical']['process']['terminal']['strict']))
    total = len(eligible)
    return dict(eligible=rate(total,len(rows)//2),excluded=dict(excluded),
        appropriate_both=rate(sum((r['normal'],r['fault'])==('RETRACT','RETRY') for r in eligible),total),
        normal_retries=rate(sum(r['normal']=='RETRY' for r in eligible),total),
        fault_retries=rate(sum(r['fault']=='RETRY' for r in eligible),total),
        retry_strict=rate(sum(r['retry_succeeded'] for r in eligible),total),pairs=eligible)


def group(rows):
    keep, switch = [[r for r in rows if r['switch']==flag] for flag in (False,True)]
    def route(subset):
        return rate(live.count(subset)['correct_destination'],len(subset))
    return dict(all=metrics(rows),normal=metrics(rows[::2]),fault=metrics(rows[1::2]),
                keep_destination=route(keep), switch_destination=route(switch),
                update_pairs=live.paired(rows,2,140),release_pairs=live.paired(rows,1,220),
                correctly_routed_release_pairs=responses(rows))


def compare(rows, old):
    need(len(rows)==len(old), 'reference panel')
    for r,p in zip(rows,old,strict=True):
        need(r['key']==sha(encode([PROTOCOL, PIN, p['key']])) and
             all(r[k]==p[k] for k in ('init','goal','switch','fault')),'mismatched baseline')
    changes = {}
    for name,sl in [('normal',slice(0,None,2)),('fault',slice(1,None,2))]:
        table = Counter()
        for a,b in zip(old[sl],rows[sl],strict=True):
            x,y = [int(r['physical']['process']['terminal']['strict']) for r in (a,b)]
            table[('both_failed','gained','lost','preserved')[2*x+y]]+=1
        changes[name] = {k:table[k] for k in ('both_failed','gained','lost','preserved')}
    return dict(online_8b=group(rows),reference_2b=group(old),paired_strict=changes)


def clocks(records):
    calls = [q for r in records for q in r['queries']]
    run = [r['row']['online'] for r in records]
    full = [r['clock']['full'] for r in run]
    return dict(episodes=len(records),control_steps=sum(c['ticks'] for c in full),
                segments=3*len(records),model_calls=len(calls),replay_count=len(records),
                input_tokens=sum(q['input_tokens'] for q in calls),generated_tokens=sum(q['reply']['tokens'] for q in calls),
                control_wall_s=round(math.fsum(c['wall_s'] for c in full),6),
                control_sim_s=round(math.fsum(c['sim_s'] for c in full),6),
                control_blocked_s=round(math.fsum(c['blocked_s'] for c in full),6),
                declaration_blocked_s=sum(r['decisions'][3]['wait_ns'] for r in run)/1e9,
                post_action_s=sum(r['post_ns'] for r in run)/1e9,
                controller_median_sim_per_wall=median(c['sim_per_wall'] for c in full),
                median_model_ms=median(q['reply']['ms'] for q in calls))


def build(parts):
    panels, all_rows, reference, inputs, records = {},[],[],{},[]
    for part in parts:
        raw = (HERE/(part+'.json.gz')).read_bytes()
        doc = json.loads(gzip.decompress(raw))
        rows = verify(part,doc)
        old, old_sha = release_forks.inputs('dev' if part=='development' else 'rest')
        panels[part] = compare(rows,old)
        panels[part]['cost_8b'] = clocks(doc['records'])
        inputs[part] = dict(online_8b=sha(raw),reference_2b=old_sha)
        all_rows.extend(rows)
        reference.extend(old)
        records.extend(doc['records'])
    if len(parts)==2:
        need(len({r['key'] for r in all_rows})==40 and len({r['trace']['manifest_sha256'] for r in records})==1,
             'duplicate episode or changed worker')
        panels['combined'] = compare(all_rows,reference)
        panels['combined']['cost_8b'] = clocks(records)
    return dict(protocol=PROTOCOL,official_aspire=False,pace=False,independent_scenes=1,
                layouts=len({r['init'] for r in all_rows}),sources=inputs,panels=panels)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    ap.add_argument('--part',choices=list(PANELS))
    ap.add_argument('--write',action='store_true')
    args=ap.parse_args()
    if args.export:
        need(args.part is not None,'specify which non-overlapping panel to export')
        export(args.part,args.export)
    report = build([args.part] if args.part else list(PANELS))
    if not args.part:
        if args.write:
            write(HERE/'card.json',report)
        need(json.loads((HERE/'card.json').read_bytes())==report,'card drift')
    for name,p in report['panels'].items():
        print(name,p['cost_8b'])
        for model in ['reference_2b','online_8b']:
            r=p[model]
            print(model, {k:r[k]['strict'] for k in ('normal','fault')},r['all']['declaration'])
            print('paired response', {k:v for k,v in r['correctly_routed_release_pairs'].items() if k!='pairs'})
