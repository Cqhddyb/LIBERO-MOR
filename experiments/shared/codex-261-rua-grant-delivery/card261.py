"""Recount two archived Hybrid service conditions. No new rollouts or decisions."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'codex-150-rua-live-budget'
REF = HERE.parent/'codex-256-rua-scheduled-outcomes'
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(REF)]
import independent256
from vla_diag_rua_grant_delivery import SCHEMA, SIDES, freeze, grade, need, pin, read

BOUND = 'b8264fca6910519ae1f9bbfc1bf43d1e208dd6e03019ea913e4030cf885210fa'
SPLITS = ('development', 'transfer')


def project(split):
    plan = read(REF/f'{split}-plan.json')
    ledger = read(REF/f'{split}-ledger.json')
    require_plan = dict(schema=SCHEMA, protocol=pin(plan), block=10, cut=240,
                        branches=dict(RETRACT='S'*28, RETRY='S'*24+'DDSS'),
                        pairs=[{k:p[k] for k in ('case', *SIDES)} for p in plan['pairs']])
    rule = freeze(require_plan)
    raw = (read(SOURCE/'pilot.json') if split == 'development' else
           json.loads(gzip.decompress((SOURCE/'transfer.json.gz').read_bytes())))
    rows, stops = [], []
    for item, previous in zip(raw['rows'], ledger['rows'], strict=True):
        s = item['physics']['spec']
        p = item['physics']['primary']
        cost = previous['cost']
        side = {'repeat':'left', 'cache':'right'}[s['camera']]
        key = s['key']
        need(ledger['plan'] == pin(plan) and pin(item) == previous['evidence'] and
             plan[side] == previous['service'] and key == cost['key'] and p['ticks'] == cost['ticks']
             and p['decision'] in require_plan['branches'] and p['decision'] == p['calls'][0]['reply']['choice']
             and p['calls'][0]['returned_ns'] < s['limit_ns'] == 14_000_000_000, 'different execution or decision')
        need((p['direct'], p['grants'], p['returns']) ==
             (previous['direct_ticks'], previous['grants'], previous['returns']), 'writer drift')
        rows.append(dict(key=key, evidence=pin(item), decision=p['decision'], ticks=p['ticks'],
                         direct_ticks=p['direct'], grants=p['grants'], returns=p['returns']))
        if p['ticks'] < 280:
            need(cost['strict'] is None and p['end'] in ('actuation_expired','sensor_expired'), 'unknown outcome')
            stops.append(dict(key=key, side=side, ticks=p['ticks'], end=p['end'], strict=None))
    return require_plan, dict(plan=rule, rows=rows), stops


def build(source=False):
    if source:
        # Isolate imports from other benchmarks, and verify the original replay and decision evidence.
        text = subprocess.check_output([sys.executable, '-B', '-I', str(REF/'project256.py')], text=True)
        need(text.splitlines()[-1] == BOUND, 'source receipts changed')
    need(independent256.verify() == BOUND, 'independent original check')
    out = {}
    for split in SPLITS:
        plan, ledger, stops = project(split)
        result = grade(plan, ledger, freeze(plan), pin(ledger))
        need(result['same_decision'] == result['pairs'] == {'development':2,'transfer':8}[split], 'unmatched')
        out[split] = dict(plan=plan, ledger=ledger, result=result, stops=stops)
    return dict(schema='rua-grant-recount-v1', original=BOUND, new_trials=0, new_inference=0, splits=out)


def verified(source=False, write=False):
    doc = build(source)
    target = HERE/'card.json'
    if write:
        need(source, 'publication requires full source verification')
        with target.open('xb') as f:
            f.write(json.dumps(doc, sort_keys=True, separators=(',',':'), allow_nan=False).encode()+b'\n')
    need(pin(read(target)) == pin(doc), 'recount differs from frozen card')
    observed = subprocess.check_output([sys.executable, '-B', '-I', '-S', str(HERE/'independent261.py')], text=True)
    need(observed.strip() == pin(doc), 'independent count differs')
    return doc


def display(doc):
    for split, entry in doc['splits'].items():
        for side, row in entry['result']['sides'].items():
            a, b = row['all'], row['after']
            print('261 |', split, {'left':'repeat', 'right':'cache'}[side], '| returns / issued', row['returns'],
                  '/', a['issued'], '| whole skill blocks / planned', a['full'], '/', a['planned_grants'],
                  '| after decision: skill ticks', b['skill_ticks'], '/', b['planned_skill_ticks'],
                  '| direct ticks', b['direct_ticks'], '/', b['planned_direct_ticks'], '| not a policy score')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', action='store_true', help='also run the original source validator (NumPy, Pillow)')
    parser.add_argument('--write', action='store_true', help='maintainer: write a new result, never overwrite')
    args = parser.parse_args()
    doc = verified(args.source, args.write)
    display(doc)
    print(pin(doc))
