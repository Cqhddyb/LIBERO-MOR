"""Recount an actual retry against an equal-length wait at the executed B route.

No simulation or model access. `review` is for trusted, verified two-bin host rows,
not the worker's self-assessment. The command-line example accepts only the
complete, independently sealed 332 and 361 panels.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'
EXCHANGE = SHARED/'codex-361-rua-return-exchange'
HERE = SHARED/'codex-365-rua-retry-witness'
sys.path.insert(0, str(EXCHANGE))
import exchange361 as exchange
sys.path.insert(0, str(SHARED/'codex-334-crossed-replication'))
import trace334 as event_reader

panel = exchange.live
pin, need = panel.pin, panel.need
INDEX = '9d06cd8b2537820e9537657a98b80856ff68925544a31c2d5c625f0c1ce5e309'
REPORT = '192ebe31dd9246671ab3f07bf6e99adb84945b110761a3f3da92b89d8d72ea95'
SWAP = '4bb6518bbbf09d7e49f5e9e3ecddd4039b3d92723be371686b5899d6daaff01d'
CARD = 'b47130404f8a0fecc1c345ea3f67a64b68d6434f3d764322f18e7406a966d4ab'


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=panel.b.wire.strict_object)


def route(first, second, initial):
    """A control's name is relative to *initial*, not relative to the user goal."""
    need(first in ('true','false') and second in ('true','false') and initial in ('ap-br','ar-bp'),
         'unresolved action or unknown initial dispatch')
    change = (second=='true') != (initial=='ap-br')
    return event_reader.ARMS[2*int(first=='true')+int(change)], event_reader.ARMS[int(change)]


def review(question, row, controls):
    """One actual 840-tick host row (or a verified tie) and its four replayed controls."""
    need(type(row['index']) is int and row['index']==question['index'] and
         [p['ticket']['arm'] for p in controls]==list(event_reader.ARMS),
         'different position or missing physical continuation')
    reg, doc = row['registration'], row['receipt']
    panel.b.v1.api.verify(reg,doc)
    expected_replay = dict(ticks=280*len(doc['returns']),physical=row['physical'],
                           images=[d['packet'] for d in doc['decisions']])
    need(pin(row['replay'])==pin(expected_replay) and
         all(reg[key]==question[key] for key in ('goal','initial','objects')) and
         all(doc['decisions'][0][key]==question[key] for key in ('question','rgb')) and
         doc['returns'][0]['end']['state']==question['handback'] and
         controls[0]['ticket']['reset']==question['reset'], 'different question, reset or replay')
    tab = panel.b.pilot.fresh.control(question,row,controls)
    first = doc['decisions'][0]['value']
    state = tab['keep']['start']
    base = dict(index=row['index'], start=state)
    if doc['arm'] is None:
        need(doc['outcome'] is None and doc['decisions'][-1]['value']=='INVALID', 'not an abstention')
        need(len(doc['returns'])==len(doc['decisions']) in (1,2), 'wrong cutoff')
        return dict(**base, action='stop', end=None, stop_at=280*len(doc['returns']))
    need(len(doc['decisions'])==2 and len(doc['returns'])==3, 'not a complete trajectory')
    actual, wait = route(first,doc['decisions'][1]['value'],question['initial'])
    need(doc['arm']==actual,'wrong realized path')
    arms = {p['ticket']['arm']:p for p in controls}
    for name in {actual, wait}:
        independently = event_reader.archive.recount300.physical(arms[name],question['goal'])
        need(all(tab[name][k]==independently[k] for k in ('start','strict','witnessed','low_impact')),
             'independent end judge differs')
    physical = arms[actual]['physical']
    obj = panel.b.h.judge.names(arms[actual]['ticket']['scene'])[0]
    fingers = physical['streams']['fingers'][obj][280:560]
    atom = question['goal'].split('-')[0]
    occupied = physical['streams']['atoms'][atom][280:560]
    y = tab[actual]
    retry = first=='true'
    stage = event_reader.classify(physical['events'][1],fingers) if retry else 'not_requested'
    if retry:
        need(tuple(y[k] for k in ('second_grip_a','second_lift_a','second_carry_a'))==
             tuple(event_reader.STAGES.index(stage)>i for i in range(3)), 'different event history')
    end = dict(strict=y['strict'],witnessed=y['witnessed'],low_impact=y['low_impact'],
               strict_only=y['strict_not_witnessed'],wait_strict=tab[wait]['strict'],
               wait_witnessed=tab[wait]['witnessed'],stage=stage,contact=any(c!='0' for c in fingers),
               uninterrupted=all(int(c)&1 for c in occupied), held_560=y['a560'],held_840=y['a840'],
               first_carry=y['first_transport'],b_carry=y['carry_b'],exclusive=y['supported_exclusive'],
               unsupported=y['unavailable'])
    need(len(occupied)==len(fingers)==280 and y['witnessed']==(y['strict'] and y['transport'] and y['supported_exclusive'])
         and end['strict_only']==(y['strict'] and not y['witnessed']), 'invalid event or witness')
    return dict(**base, action='retry' if retry else 'wait',end=end)


def summarize(records):
    """Count terminal success, witness gaps and observed action stages without adding scores."""
    need(records and len({x['index'] for x in records})==len(records),'missing or duplicate positions')
    need(all((r['action']=='stop' and r['end'] is None and r.get('stop_at') in (280,560)) or
             (r['action'] in ('wait','retry') and r['end'] is not None and 'stop_at' not in r) for r in records),
         'missing or imputed final outcome')
    complete = [r for r in records if r['end'] is not None]
    retries = [r for r in complete if r['action']=='retry']
    gap = [r for r in complete if r['end']['strict_only']]

    def breakdown(subset):
        outcomes = [r['end'] for r in subset]
        def partition(metric):
            return dict(Counter(('both' if y[metric] else 'loss') if y['wait_'+metric] else
                                ('gain' if y[metric] else 'neither') for y in outcomes))
        return dict(n=len(outcomes), by_start=dict(Counter(r['start'] for r in subset)),
                    actions=dict(Counter(r['action'] for r in subset)),
                    stages=dict(Counter(y['stage'] for y in outcomes)),
                    matched={k:partition(k) for k in ('strict','witnessed')},
                    counts={k:sum(y[k] for y in outcomes) for k in (
                        'strict','witnessed','low_impact','strict_only','wait_strict','wait_witnessed',
                        'contact','uninterrupted','held_560','held_840','first_carry','b_carry','exclusive','unsupported')})

    def retained(r):
        y = r['end']
        return (r['start']=='ready' and y['stage']!='carry' and y['strict'] and y['wait_strict']
                and y['held_560'] and y['held_840'])

    def recovered(r):
        y = r['end']
        return r['start']=='wrong_bin' and y['stage']=='carry' and y['witnessed'] and not y['wait_strict']

    return dict(n=len(records),stopped=len(records)-len(complete),complete=breakdown(complete),
                strict_without_witness=breakdown(gap),retry=breakdown(retries),
                retry_by_start={s:breakdown([r for r in retries if r['start']==s])
                                for s in sorted({r['start'] for r in retries})},
                retained_without_confirmed_carry=sum(retained(r) for r in retries),
                retained_uninterrupted=sum(retained(r) and r['end']['uninterrupted'] for r in retries),
                recovered_with_carry=sum(recovered(r) for r in retries))


def build():
    """Return the card and trace together, never a score from a partial cohort."""
    root = exchange.PANEL
    idx, primary = root/'index-8b.json',root/'report-8b.json'
    joined = exchange.build(idx,INDEX,primary,REPORT)
    need(pin(joined)==SWAP==pin(read(EXCHANGE/'exchange-8b.json')),'secondary report differs')
    report = read(primary)
    index = read(idx)
    need(pin(report)==REPORT and pin(index)==INDEX,'changed evidence')
    bank = panel.receive.reference()
    rows, strata = [], {s:[] for s in exchange.SURFACES}
    for block,lock in enumerate(index['receipts']):
        ledger,_,receipt = panel.large.read(root/'receipts'/f'8b-{block:02d}')
        need(pin(receipt)==lock and pin(ledger)==receipt['ledger'], 'changed ledger')
        for item in ledger['records']:
            i = len(rows)
            need(item['index']==i,'registration order')
            q,ticket,_ = panel.b.inputs()[i]
            k = 4*(i//2)
            r = review(q,item,bank[k:k+4])
            rows.append(r)
            strata[ticket['scene'].split('--')[1]].append(r)
    total = summarize(rows)
    surfaces = {key:summarize(value) for key,value in strata.items()}
    for name, summary in [('all',total), *surfaces.items()]:
        expected = report['summary'] if name=='all' else report['by_group']['surface:'+name]
        need(summary['n']==4*expected['resets'] and
             summary['strict_without_witness']['n']==expected['strict_without_witness'],'coverage mismatch')
        for metric in panel.METRICS:
            ref = expected['outcomes'][metric]
            need(summary['complete']['counts'][metric]==ref['overall']['yes'],'different endpoint')
            if metric!='low_impact':
                paired=summary['retry']['matched'][metric]
                need(all(paired.get(k,0)==ref['retry_'+k+'_at_chosen_destination'] for k in ('gain','loss')),
                     'retry control disagreement')
    need(total['n']==640 and total['stopped']==report['grants']['first_invalid']+report['grants']['second_invalid']
         and total['retry']['n']==report['score']['total']['retry'], 'panel incomplete')
    card = dict(schema='rua-retry-event-card-v1',primary=REPORT,exchange=SWAP,controls=report['controls'],
                trace=pin(rows),all_positions=total,by_surface=surfaces,new_model_calls=0,new_trials=0)
    need(pin(card)==CARD,'different process card')
    return card, rows


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument('--save-new',type=Path)
    mode.add_argument('--position',type=int,metavar='0..639',nargs='+',
                      help='Inspect verified positions after the complete recount')
    args=cli.parse_args()
    if args.position and not all(0<=i<640 for i in args.position):
        cli.error('position outside 0..639')
    result, rows=build()
    if args.save_new:
        with args.save_new.open('xb') as f:
            f.write(json.dumps(result,allow_nan=False,sort_keys=True,indent=2).encode()+b'\n')
    else:
        need(pin(read(HERE/'card.json'))==CARD,'changed published card')
    print(pin(result))
    print(json.dumps([rows[i] for i in args.position] if args.position else result['all_positions'],sort_keys=True))
