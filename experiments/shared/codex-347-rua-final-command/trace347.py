"""Post-hoc: distinguish changes to the available paths from changes on a chosen path."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit347 as original
from audit347 import HERE,reader as command,pin,need

PARENT = '53dba8bcdf3f8f4fab8ae8470d01168f2a274e2b334f73fa2cc548fdb44e8429'
ORDER = ('ready_wait','ready_retry','wrong_wait','wrong_retry')


def physical():
    source,grids = command.controls()
    verify = command.checked
    schedule = verify.read(verify.HERE/'plan.json.gz')
    fresh = verify.read(verify.HERE/'receipts.json.gz')
    need(pin(schedule)==verify.PLAN and pin(fresh)==verify.LEDGER, 'physical input changed')
    _,lookup = verify.original.schedule(schedule['assignments'])
    tables = {}
    for mode in command.MODES:
        branches = source if mode=='f32' else command.terminal_variant(mode,'01',source,lookup,fresh)
        tables[mode] = {(t['slot'],t['branch'],t['arm']):r['physical'] for r in branches for t in [r['ticket']]}
        need(len(tables[mode])==32,'lost path')
    return grids,tables


def four(grid,slot,goal):
    """Encode only paths to B's requested destination; never substitute these for actual choices."""
    bits = {}
    for initial in command.op.GOALS:
        branches = grid[slot,goal,initial]
        state = branches['keep']['start']
        need({v['start'] for v in branches.values()}=={state} and state in ('ready','wrong_bin'),
             'unresolved or inconsistent first delivery')
        options = ('keep','regrasp_a') if initial==goal else ('reroute_b','both')
        need(state not in bits and all(type(branches[k]['strict']) is bool for k in options),'missing opposite start')
        bits[state] = ''.join(str(int(branches[k]['strict'])) for k in options)
    return bits['ready']+bits['wrong_bin']


def delta(a,b):
    need(all(isinstance(v,str) and len(v)==4 and set(v)<=set('01') for v in (a,b)), 'incomplete options')
    return dict(entered=a!='1001' and b=='1001',exited=a=='1001' and b!='1001',
                paths_gained=[name for name,l,r in zip(ORDER,a,b,strict=True) if l+r=='01'],
                paths_lost=[name for name,l,r in zip(ORDER,a,b,strict=True) if l+r=='10'])


def last_window(d,goal):
    stream = d['streams']
    a,b = goal.split('-')
    need(len(stream['fingers'])==5 and len(stream['atoms'])==4 and
         all(len(s)==840 for g in ('atoms','fingers') for s in stream[g].values()), 'incomplete final window')
    hits = {k:sum(c in '13' for c in stream['atoms'][k][-10:]) for k in (a,b)}
    free = sum(all(v[t]=='0' for v in stream['fingers'].values()) for t in range(830,840))
    return dict(A=hits[a],B=hits[b],free=free,strict=hits[a]==hits[b]==free==10)


def build():
    card = original.build()
    need(pin(card)==PARENT==pin(json.loads((HERE/'card.json').read_bytes())), 'original decision card')
    grids,paths = physical()
    cases = []
    for slot,goal in sorted({k[:2] for k in grids['f32']}):
        bits = {mode:four(grid,slot,goal) for mode,grid in grids.items()}
        for subject in card['participants'].values():
            for mode,value in bits.items():
                required = subject['metrics']['strict'][mode]['required']
                need((value=='1001')==([slot,goal] in required), 'different switch definition')
        cases.append(dict(slot=slot,goal=goal,options=bits,
                          changes={m:delta(bits['f32'],bits[m]) for m in command.MODES[1:]}))
    trials = {}
    for key,subject in card['participants'].items():
        group = []
        for row in subject['rows']:
            slot,goal,initial = row['position']
            arm = row['arm']
            base = dict(index=row['index'],arm=arm,position=row['position'])
            if arm is None:
                need(row['grants']<3 and all(not v['strict'] for v in row['outcomes'].values()), 'censored claim')
                group.append(dict(base,windows=None,commands_correct=None,flips=None))
                continue
            windows = {m:last_window(bank[slot,initial,arm],goal) for m,bank in paths.items()}
            correct = row['outcomes']['f32']['correct']
            for m,v in windows.items():
                need(v['strict']==row['outcomes'][m]['strict'] and row['outcomes'][m]['correct']==correct,
                     'different endpoint or commands')
            flips = {m:int(windows[m]['strict'])-int(windows['f32']['strict']) for m in command.MODES[1:]}
            group.append(dict(base,commands_correct=correct,windows=windows,flips=flips))
        need(len(group)==16 and sum(r['windows'] is not None for r in group)==subject['final_grants'],
             'incomplete subject')
        trials[key] = group
    return dict(parent=PARENT,order=list(ORDER),pairs=cases,choices=trials)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--publish',action='store_true')
    args = cli.parse_args()
    result = build()
    out = HERE/'branches.json'
    raw = (json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if args.publish:
        with out.open('xb') as f:
            f.write(raw)
    need(out.read_bytes().replace(b'\r\n',b'\n')==raw,'different branch report')
    print(pin(result))
    for r in result['pairs']:
        print(r['slot'],r['goal'],r['options'])
    for peer,rows in result['choices'].items():
        for r in rows:
            if r['flips'] and any(r['flips'].values()):
                print(peer,r)
