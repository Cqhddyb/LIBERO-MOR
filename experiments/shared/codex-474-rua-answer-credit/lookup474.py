"""Read-only join of answer ledgers and physically supported gripper alternatives. No simulation."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SLOT = HERE.parent/'codex-473-rua-expiring-authority'
sys.path[:0] = [str(HERE),str(SLOT)]
import timing474 as timing
import reader473 as physical
from timing474 import cli, need, pin, read

PHYSICAL = 'e7a9543028314c7e941d56e278b6834d2b8e756d2ba9dae7f47e89661cb24a90'
TIMING = '3a053a968bc8037ed02e35cfcd5cbcf48a2d410b42da15e2b62c623bf2117632'
RULES = ('last','skill')
CLOCKS = ('lockstep','quarter_reference','recorded')


def identity(row):
    return row['start'],row['role'],row['handoff']


def book():
    evidence = physical.example()
    need(pin(evidence)==PHYSICAL and evidence==read(SLOT/'summary.json'), 'different motor schedules')
    panel = read(cli.CROSS/'panel.json')
    base = read(timing.a.v.LIVE/'report.json')
    need(pin(panel)==cli.PANEL and pin(base)==panel['source'], 'different lockstep decisions')
    answers = {(r['start'],r['role']):r for r in panel['rows']}
    by_row = {(identity(r),r['policy'],r['mode']):r for r in evidence['rows']}
    need(len(by_row)==128 and len(answers)==16, 'incomplete physical crossing')
    table = {}
    for x in base['rows']:
        i,j,h = x['start'],x['role'],x['end']
        key = i,j,h
        code = 'H' if h==150 else 'L'
        labels = answers[i,j]['strict']
        lock = (labels[code+'L'],labels[code+'H'])  # index 0 = open, index 1 = hold
        need(x['hold'] is False and x['live']['hold'] is False and x['inverse']['hold'] is True and
             lock==(x['live']['strict'],x['inverse']['strict']), 'unexpected mapping of the released actions')
        for rule in RULES:
            q = by_row[key,rule,'quarter']
            full = by_row[key,rule,'full']
            silent = q['outcomes']['no_reply']['strict']
            due = (x['roundtrip_ns']+199_999_999)//200_000_000
            size = q['authority_ticks_left']
            need(0<size<40 and size==40-due and full['authority_ticks_left']==0 and
                 all(y['strict']==silent for y in full['outcomes'].values()) and (key,rule) not in table,
                 'inconsistent timing, silence or duplicate')
            quarter = tuple(q['outcomes'][a]['strict'] for a in ('selected','opposite'))
            table[key,rule] = dict(silent=silent,reference=size,
                                   by_remaining={40:lock,size:quarter,0:(silent,silent)})
    need(len(table)==64, 'missing decisions')
    return table


def lookup(row,item,mode):
    need(mode in CLOCKS and type(row['hold']) is bool, 'unknown choice or clock')
    ticks = {'lockstep':40,'quarter_reference':item['reference'],'recorded':row['authority_ticks_left']}[mode]
    need(type(ticks) is int and 0<=ticks<=40, 'invalid authority')
    candidate = item['by_remaining'].get(ticks)
    base = item['silent']
    need(item['by_remaining'][40][int(row['hold'])]==row['lockstep_strict'], 'wrong handoff')
    out = dict(start=row['start'],role=row['role'],handoff=row['handoff'],wording=row['wording'],
               remaining=ticks,covered=candidate is not None,silent=base)
    if candidate is None:
        return dict(**out,strict=None,split=None,delta=None)
    strict = candidate[int(row['hold'])]
    split = candidate[0]!=candidate[1]
    need(ticks or candidate==(base,base), 'expired answer cannot change a command')
    return dict(**out,strict=strict,split=split,delta=int(strict)-int(base))


def group(rows):
    known = [x for x in rows if x['covered']]
    complete = len(known)==len(rows)
    need(rows and len({(identity(x),x['wording']) for x in rows})==len(rows), 'empty or duplicate group')
    silent = sum(x['silent'] for x in rows)
    baseline = dict(n=len(rows),missing=len(rows)-len(known),silent=silent,
                    active=sum(bool(x['remaining']) for x in rows))
    if not complete:
        return dict(**baseline,strict=None,rescues=None,harms=None,success_without_authority=None,
                    chosen_on_splits=None,indistinguishable=None)
    rescue = sum(x['delta']==1 for x in rows)
    harm = sum(x['delta']==-1 for x in rows)
    score = sum(x['strict'] for x in rows)
    decisive = [x for x in rows if x['split']]
    need(score==silent+rescue-harm and all(x['remaining'] or not x['delta'] for x in rows), 'invalid attribution')
    return dict(**baseline,strict=score,rescues=rescue,harms=harm,
                success_without_authority=sum(x['strict'] and x['remaining']==0 for x in rows),
                chosen_on_splits=cli.rate(sum(x['strict'] for x in decisive),len(decisive)),
                indistinguishable=len(rows)-len(decisive))


def robust(rows,fields,size):
    sets = {}
    for x in rows:
        sets.setdefault(tuple(x[k] for k in fields),[]).append(x)
    need(len(sets)*size==64 and all(len(v)==size for v in sets.values()), 'unbalanced groups')
    complete = [v for v in sets.values() if all(x['covered'] for x in v)]
    return dict(groups=len(sets),missing=len(sets)-len(complete),
                all_pass=sum(all(x['strict'] for x in v) for v in sets.values()) if len(complete)==len(sets) else None)


def condition(rows):
    need(len(rows)==64 and all(r['wording'] in cli.WORDINGS and r['handoff'] in (150,210) for r in rows),
         'wrong cohort')
    cells = {str(h):{w:group([x for x in rows if (x['handoff'],x['wording'])==(h,w)])
                     for w in cli.WORDINGS} for h in (150,210)}
    need(all(g['n']==16 for block in cells.values() for g in block.values()),'wrong denominator')
    return dict(total=group(rows),strata=cells,both_wordings=robust(rows,('start','role','handoff'),2),
                full_requests=robust(rows,('start','role'),4),full_starts=robust(rows,('start',),16))


def expand(report,table):
    need(report['panel']==cli.PANEL and report['version']==cli.VERSION and report['certified'] is False,
         'different panel')
    return {(rule,m):[lookup(r,table[identity(r),rule],m) for r in report['rows']]
            for rule in RULES for m in CLOCKS}


def project(report,matrix):
    return dict(actor=report['actor'],answer_seal=report['ledger'],time_seal=report['timers'],
                availability=report['overall'],conditions={rule:{m:condition(matrix[rule,m]) for m in CLOCKS}
                for rule in RULES})


def paired(left,right):
    need(len(left)==len(right)==64 and all(x['covered'] and y['covered'] and
         (identity(x),x['wording'],x['silent'])==(identity(y),y['wording'],y['silent'])
         for x,y in zip(left,right,strict=True)),'mismatched answers or partial support')
    counts = timing.a.paired([x['strict'] for x in left],[x['strict'] for x in right])
    diffs = [(x,y) for x,y in zip(left,right,strict=True) if x['strict']!=y['strict']]
    equal_slot = sum(x['remaining']==y['remaining'] and x['split'] and y['split'] for x,y in diffs)
    return dict(**counts,disagree=len(diffs),same_slot_choice_difference=equal_slot,
                disagreement_with_unequal_time=len(diffs)-equal_slot)


def example():
    clocks = timing.example()
    need(pin(clocks)==TIMING, 'unrecognized participant clocks')
    table = book()
    matrices = {label:expand(doc,table) for label,doc in clocks['cases'].items()}
    return dict(panel='answer-credit',physical=PHYSICAL,timing=TIMING,exploratory=True,
                new_executions=0,new_model_requests=0,online_score=None,
                cases={k:project(v,matrices[k]) for k,v in clocks['cases'].items()},
                paired={rule:{m:paired(matrices['2B'][rule,m],matrices['8B'][rule,m]) for m in CLOCKS}
                        for rule in RULES})


def text_card(card):
    lines = ['64 wording checks, 32 physical decision points, 16 requests, 4 starts. Lookup only.',
             'Reference quarter time is shared, not a measured speedup. No new online model scores.',
             'Actor | Fallback | Clock | Active / 64 | Strict, silent (each / 64) | Rescues, harms | Chosen on splits | Requests passing all four']
    for k,g in card['cases'].items():
        for rule in RULES:
            for m in CLOCKS:
                x = g['conditions'][rule][m]
                t = x['total']
                if t['missing']:
                    lines.append(f"{k} | {rule} | {m} | unsupported for {t['missing']} checks; no aggregate")
                    continue
                sel = t['chosen_on_splits']
                rate = f"{sel['count']}/{sel['denominator']}" if sel['denominator'] else 'n/a'
                lines.append(f"{k} | {rule:5} | {m:17} | {t['active']}/64 | {t['strict']}, {t['silent']} | "
                             f"{t['rescues']}, {t['harms']} | {rate} | {x['full_requests']['all_pass']}/16")
    return '\n'.join(lines)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='cmd',required=True)
    show = subs.add_parser('example')
    submit = subs.add_parser('score')
    cli.external_args(submit)
    for sub in (show,submit):
        sub.add_argument('--text',action='store_true')
    args = parser.parse_args()
    if args.cmd=='score':
        report = cli.submitted(args)
        matrix = expand(report,book())
        doc = dict(panel='answer-credit',physical=PHYSICAL,certified=False,new_executions=0,new_model_requests=0,
                   online_score=None,cases={'external':project(report,matrix)})
    else:
        doc = example()
        need(doc==read(HERE/'credit.json'), 'changed release')
    print(text_card(doc) if args.text else json.dumps(doc,sort_keys=True,allow_nan=False))
