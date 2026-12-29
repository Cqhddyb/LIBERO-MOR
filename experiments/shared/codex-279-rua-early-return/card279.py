"""Paired outcomes, not a hand-back success rate. Standard library only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit279 as audit
from audit279 import HERE,PLAN,KINDS,digest,read,quality,need


def describe(rows):
    marks = [quality.events(p['process']) for p in rows]
    f = quality.follow.summarize([hold for _,hold in marks],280)
    return dict(n=len(rows),strict=f['strict'],ever=f['ever_strict'],lost=f['ever_strict']-f['strict'],
                strict20=f['strict20_given_followed'],late=f['categories']['late'],
                lost_after_pass=f['lost_at_end_after_pass'],
                **{k:sum(flags[k] for flags,_ in marks) for k in ('tolerant','other_run3')})


def compare(trials):
    baseline = [base for _,base,_ in trials]
    hold = [alt for _,_,alt in trials]
    before,after = describe(baseline),describe(hold)
    pairs = {}
    for k in ('strict','tolerant'):
        cells = Counter(tuple(quality.events(p['process'])[0][k] for p in (a,b))
                        for a,b in zip(baseline,hold,strict=True))
        pairs[k] = dict(kept=cells[1,1],lost=cells[1,0],gained=cells[0,1],neither=cells[0,0])
    saved = future = novel = cut = 0
    for j,base,alt in trials:
        a,b = (p['process']['terminal'] for p in (base,alt))
        if not a['strict'] and b['strict']:
            if a['strict_first'] is None:
                novel += 1
            elif a['strict_first']>j['trigger']:
                future += 1
            else:
                saved += 1
        if a['strict'] and not b['strict'] and j['trigger']<a['strict_first']:
            cut += 1
    c = pairs['strict']
    need(saved+future+novel==c['gained'] and c['kept']+c['lost']==before['strict'] and
         c['kept']+c['gained']==after['strict'],'pair accounting drift')
    return dict(before=before,after=after,pairs=pairs,original_ever_ending_strict=c['kept']+saved+future,
                saved_from_reached_prefix=saved,original_loss_but_not_reached_at_return=future,
                new_from_never=novel,lost_if_returned_before_first=cut)


def relation(a,b):
    if a is None:
        return 'neither' if b is None else 'strict_only'
    if b is None:
        return 'opening_only'
    return 'opening_first' if a<b else 'strict_first' if a>b else 'same_tick'


def panel(paths):
    out = {}
    for mode in KINDS:
        trials = paths[mode]
        need(len(trials)==len({j['slot'] for j,_,_ in trials})==63,'missing paired start')
        active = [row for row in trials if 'key' in row[0]]
        ends = [j['trigger'] for j,_,_ in active]
        out[mode] = dict(all=compare(trials),early=compare(active),
                         no_trigger=sum(j['trigger'] is None for j,_,_ in trials),
                         at_horizon=sum(j['trigger']==280 for j,_,_ in trials),
                         skill_ticks=sum(ends),direct_ticks=280*len(ends)-sum(ends),
                         first=min(ends,default=None),last=max(ends,default=None))
    times = Counter()
    for (j,base,_),(k,ref,_) in zip(paths['command'],paths['privileged'],strict=True):
        need(j['slot']==k['slot'] and base is ref,'different original commands')
        times[relation(j['trigger'],k['trigger'])] += 1
    return dict(arms=out,ordering=dict(times))


def calculate():
    plan,base,motions,records = audit.evidence()
    need(len(records)==len(motions)==126,'no score from a partial batch')
    sources = {src:{k:[] for k in KINDS} for src in audit.old.SOURCES}
    for j in plan['paths']:
        p = base[j['row']]
        alt = motions[j['key']] if 'key' in j else p
        sources[j['source']][j['mode']].append((j,p,alt))
    return dict(schema='rua-early-return-card-v1',plan=PLAN,receipts=digest(records),paired_starts=63,
                excluded_pairs=5,original_score=None,baseline_reused=len(base),no_op_reused=len(plan['paths'])-len(records),
                new_controls=len(records),validated_returns=sum(t['host']['stale_refused'] for t in records),
                ticks=280,hz=20,policy_calls=0,by_source={s:panel(paths) for s,paths in sources.items()})


def verify(write=False):
    report = calculate()
    check = subprocess.check_output([sys.executable,'-B','-I','-S',str(HERE/'independent279.py')])
    need(digest(json.loads(check))==digest(report),'standalone reader disagrees')
    path = HERE/'card.json'
    if write:
        with path.open('xb') as f:
            f.write(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n')
    need(digest(read(path))==digest(report),'unexpected card')
    return report


def display(report):
    print('279 | fixed commands, no new inference | 63 shared starts, strict at 280 ticks')
    for source,data in report['by_source'].items():
        for mode,arm in data['arms'].items():
            v = arm['all']
            print(source,mode,'(judge only)' if mode=='privileged' else '(command only)',
                  'early',arm['early']['after']['n'],'|',v['before']['strict'],'->',v['after']['strict'],
                  '|',v['pairs']['strict'],'| saved after reaching',v['saved_from_reached_prefix'])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true')
    data = verify(cli.parse_args().write)
    print(digest(data))
    display(data)
