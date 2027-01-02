"""Verify public one-shot fixture receipts without importing a physics engine."""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import controls487 as c
from long487 import check, read, encode, digest, OVEN, PLATES, WHITE, YELLOW, HERE


def frames(word):
    check(type(word) is str and re.fullmatch('[01]{40}', word), 'expected 40 binary steps')
    return {i for i,x in enumerate(word) if x=='1'}


def window(indices):
    word = ''.join('1' if k in indices else '0' for k in range(40))
    start = word.find('1'*10)
    return dict(strict=word.endswith('1'*10), first=None if start<0 else start+10,
                strict20=None if start<0 or start>10 else word[start+10:start+30]=='1'*20)


def review(task, name, row):
    check(set(row)=={'atoms','contact','native','trace','a','b','drift_um','correct_tail','terminal_matches'} and
          re.fullmatch('[a-f0-9]{64}',row['trace']) and type(row['drift_um']) is int and row['drift_um']>=0, 'header')
    a1,a2,b1,b2 = data = [frames(s) for s in row['atoms']]
    occupied = frames(row['contact'])
    check(a1 & a2 == frames(row['native']), 'native success mismatch')
    for k, idx in [('a',a1&a2),('b',b1&b2)]:
        check(encode(row[k]) == encode(window(idx-occupied)), 'window mismatch')
    want = {'untouched':'0000', 'full_a':'1101' if task==OVEN else '1100',
            'full_b':'0111' if task==OVEN else '0011', 'b_first':'0010',
            'b_second':'0101' if task==OVEN else '0001'}[name]
    tail = set(range(30,40))
    correct = all((s&tail) == (tail if w=='1' else set()) for s,w in zip(data,want,strict=True))
    verdict = (row['a']['strict'],row['b']['strict']) == (name=='full_a',name=='full_b')
    check(row['correct_tail'] is correct and row['terminal_matches'] is verdict, 'fabricated verdict')
    return correct, verdict, bool(occupied)


def audit(doc, phase):
    check(set(doc)=={'phase','grant','rows'} and doc['phase']==phase and doc['grant']==c.pin(phase), 'grant')
    rows = doc['rows']
    check([(r['task'], r['slot']) for r in rows]==c.schedule(phase), 'schedule')
    check(len({r['handover'] for r in rows})==len(rows), 'repeated states')
    summary = {}
    for task in (OVEN,PLATES):
        group = [r for r in rows if r['task']==task]
        totals = dict(starts=len(group), holds=0, correct_atoms=0, terminal_matches=0, fingers=0,
                      positive_a=0, positive_b=0, retained_a=0, retained_b=0, false_b=0, missed_b_by_original=0,
                      sensor_raw=0, sensor_detected=0, max_drift_um=0)
        for row in group:
            check(set(row)=={'task','slot','cases','sensor','handover'} and type(row['slot']) is int and
                  re.fullmatch('[a-f0-9]{64}',row['handover']) and set(row['cases'])==set(c.CASES) and
                  set(row['sensor'])=={WHITE,YELLOW}, 'unexpected receipt')
            for sense in row['sensor'].values():
                check(set(sense)=={'raw','detected','advanced'} and sense['advanced'] is False and
                      type(sense['raw']) is type(sense['detected']) is bool, 'static sensor control')
                totals['sensor_raw'] += sense['raw']
                totals['sensor_detected'] += sense['raw'] and sense['detected']
            for case, detail in row['cases'].items():
                correct, verdict, touched = review(task,case,detail)
                totals['holds'] += 1
                totals['correct_atoms'] += correct
                totals['terminal_matches'] += verdict
                totals['fingers'] += touched
                totals['max_drift_um'] = max(totals['max_drift_um'],detail['drift_um'])
                for key in ('a','b'):
                    if case=='full_'+key:
                        totals['positive_'+key] += detail[key]['strict']
                        totals['retained_'+key] += detail[key]['strict20'] is True
                totals['false_b'] += case!='full_b' and detail['b']['strict']
                totals['missed_b_by_original'] += detail['b']['strict'] and not detail['native'].endswith('1'*10)
        summary[task] = totals
    return summary


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase', choices=c.GROUPS)
    cli.add_argument('--receipt', type=Path)
    args = cli.parse_args()
    data = read(args.receipt or HERE/(args.phase+'.json'))
    print(audit(data,args.phase))
    print(digest(encode(data)))
