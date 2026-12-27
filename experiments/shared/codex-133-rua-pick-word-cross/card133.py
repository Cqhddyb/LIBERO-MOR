"""Verify and score isolated pickup questions, with repeats collapsed by public content."""
from __future__ import annotations

import argparse
from pathlib import Path

import exam133 as e
from exam133 import HERE, MODES, encode, need, sha, skill, wire
from vla_diag_rua_pickup import Pick, score, compare

ROSTER = '31ffbf0472dff59c7e79019f2ffb9fe4affccd380f2b493b60f87afeb00b2f9a'
PILOT = 'da13b2ed178e1c9cfeaa76c6fec27329824613b4b2d2e631b0310d020d9dd35a'


def panel(doc,answers,ids):
    grid = {}
    for c in doc['cells']:
        index = c['init'],c['mode'],c['item'],c['dest']
        k = c['id']
        word = answers[k]['reply']['choice']
        value = None if word=='INVALID' else wire.OPTIONS[0].index(word)
        grid[index] = Pick(k,c['item'],c['dest'],value)
    need(len(grid)==80, 'not a full cross')
    def blocks(mode):
        return [[grid[i,mode,t,d] for t in (0,1) for d in (0,1)] for i in ids]
    tracks = {mode:score(blocks(mode)) for mode in MODES}
    changes = {mode:compare((grid[i,'both',t,d],grid[i,mode,t,d]) for i in ids for t in (0,1) for d in (0,1))
               for mode in MODES[1:]}
    return dict(layouts=list(ids),tracks=tracks,compared_to_both=changes)


def summary(log):
    doc,_ = e.locked()
    rows,gates = log['records'],log['gates']
    need(set(log)=={'version','roster','records','gates'} and log['version']==e.VERSION and
         log['roster']==sha(encode(doc)+b'\n')==ROSTER, 'unknown roster')
    need(len(rows)==54 and sha(encode(rows[:4]))==PILOT, 'partial or changed pilot')
    need(len(gates)==2 and set(gates)=={r['gate'] for r in rows} and all(
        x['gate']==rows[0 if i<4 else 4]['gate'] for i,x in enumerate(rows)), 'wrong session')
    for k,gate in gates.items():
        need(sha(encode(gate))==k and e.synthetic(gate)==doc['synthetic'],'different gate')
    answers = {k:values[0][1] for k,values in e.parents()[1].items()}
    for key,row in zip(doc['jobs'],rows,strict=True):
        need(set(row)=={'key','gate','call'} and row['key']==key and key not in answers, 'duplicate or wrong job')
        answers[key] = row['call']
    need(set(answers)==set(doc['entries']),'missing control')
    for key,query in answers.items():
        e.check_call(doc,key,query)
    return dict(version=e.VERSION,roster=ROSTER,ledger=sha(encode(log)+b'\n'),cells=len(doc['cells']),
                unique=len(answers),fresh_calls=len(rows),reused_inputs=len(e.parents()[1]),new_episodes=0,
                dev=panel(doc,answers,[0]),transfer=panel(doc,answers,[1,2,3,4]))


def check():
    report = summary(skill.read(HERE/'answers.json'))
    need(encode(report)+b'\n'==skill.raw(HERE/'card.json'),'card mismatch')
    return report


def display(card):
    def fmt(r):
        return str(r['n'])+'/'+str(r['d']) if r['d'] else 'NA'
    print('133 | pickup word cross, 64 distinct inputs, 54 new decisions, no additional physical trials')
    for mode,p in card['transfer']['tracks'].items():
        print(mode,'| distinct',p['distinct_inputs'],'| correct',fmt(p['single']),
              '| both package names',fmt(p['both_targets']),'| complete image sets',fmt(p['all_four']),
              '| changes with receiver',fmt(p['changed_with_destination_if_legal']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        log = e.load(args.export,e.locked()[0])
        report = summary(log)
        e.write(HERE/'answers.json',log)
        e.write(HERE/'card.json',report)
    display(check())
