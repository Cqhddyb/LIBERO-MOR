"""Public roster and strict verification for independent readiness, not policy scoring."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PRE = HERE.parent / 'codex-229-rua-live-fleet-parity'
sys.path.insert(0,str(PRE))
import live229 as fixture
from plan229 import LIMIT, PINS, fleet, locked, need, skill, encode

MODE = 'per-instance-ready-230-v1'
PARENTS = {'pilot':'23dd1a42d5a6aea93f0a471eddc233ba9eb4f50182ba7ac78066e8a595d66208',
           'transfer':'a3edc2809c521f2e66b175c7ea38321aaddd0ce41112f6f05576324c4728a380'}
PLAN = '9d2590db40cf27f944ce66198e25a74ab926ea6426a74dd58b144d3a86614fe1'
STEPS = ('start','waiting','ready','submitted','returned','sent','resumed','finish')


def parent(part):
    ledger = fleet.read(PRE / ('pilot.json' if part == 'pilot' else 'transfer.json.gz'))
    need(fleet.pin(ledger) == PARENTS[part] and fleet.score(locked(part),ledger)['paired'] in (8,32),
         'incomplete serial or reverse control')
    return ledger


def schedule():
    result = dict(mode=MODE,limit_ns=LIMIT,controls=PARENTS,inputs=PINS,parts={})
    all_ids = set()
    for part in PARENTS:
        source = parent(part)
        waves = []
        for group, evidence in zip(locked(part)['waves'],source['waves'],strict=True):
            ids = [fleet.run_key(v['key'],MODE) for v in group['slots']]
            others = [row['episode'] for m in ('serial','fleet') for row in evidence[m]]
            all_ids.update(ids+others)
            waves.append(dict(index=group['index'],episodes=ids))
        result['parts'][part] = waves
    need(len(all_ids) == 120, 'non-unique identity')
    return result


def roster(part):
    spec = schedule()
    need(fleet.pin(spec) == PLAN and encode(spec) == encode(fleet.read(HERE/'plan.json')), 'plan drift')
    return spec['parts'][part]


def validate(part, data):
    need(set(data) == {'plan','part','waves'} and data['plan'] == PLAN and data['part'] == part, 'wrong run')
    expected, control = roster(part), parent(part)
    last = -1
    for ids,wave,old in zip(expected,data['waves'],control['waves'],strict=True):
        need(set(wave) == {'index','rows'} and type(wave['index']) is int and wave['index'] == ids['index'],
             'wave changed')
        for slot,(ep,row,a,b) in enumerate(zip(ids['episodes'],wave['rows'],old['serial'],old['fleet'],strict=True)):
            need(set(row) == {'slot','episode','trace','sensors','camera_ns','ns'} and type(row['slot']) is int
                 and row['slot'] == slot and row['episode'] == ep, 'wrong ticket')
            for k in ('trace','sensors'):
                need(encode(row[k]) == encode(a[k]) == encode(b[k]), 'physical or sensor stream drift')
            ns = row['ns']
            need(set(ns) == set(STEPS) and all(type(t) is int for t in ns.values()) and last < ns['start'] and
                 all(ns[x]<ns[y] for x,y in zip(STEPS,STEPS[1:])) and ns['finish']-ns['start'] < LIMIT,
                 'deadline, overlap or time ordering')
            need(type(row['camera_ns']) is int and 0 < row['camera_ns'] <=
                 ns['finish']-ns['resumed']+ns['waiting']-ns['start'], 'invalid sensor time')
        last = max(v['ns']['finish'] for v in wave['rows'])
    return fleet.pin(data)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        skill.save(HERE/'plan.json',schedule())
    else:
        for part in PARENTS:
            roster(part)
    print(fleet.pin(schedule()))
