"""Verify matched native-control receipts and rebuild the Atlas physical-intervention card."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path
from statistics import median

import closed_loop as cl
from physical import HERE, MODES, PROTOCOL, encode, locked, need, read, references, sha, store

PARTS = {'development': range(8), 'other_starts': range(8, 40)}


def ratio(k, n):
    need(0 <= k <= n, 'invalid opportunity count')
    return dict(numerator=k, denominator=n, rate=round(k/n, 6) if n else None)


def distribution(values):
    xs = [v for v in values if v is not None]
    return dict(n=len(xs), minimum=min(xs), median=median(xs), maximum=max(xs)) if xs else None


def outcome(row):
    p = row['physical']['process']
    t, q = p['terminal'], p['quality']
    first = t['strict_first']
    need(t['strict'] == (t['goal_maintained'] and not t['terminal_contact_steps']) and
         (not t['strict'] or first is not None) and
         t['endpoint_strict_loss'] is (not t['strict'] if first is not None else None), 'strict drift')
    need(q['tolerant'] == (t['goal_maintained'] and p['targets_released'] and p['collateral']['minimal_effect']),
         'tolerant drift')
    return dict(touch=t['touch_first'] is not None, grasp=t['grasp_first'] is not None,
                goal_maintained=t['goal_maintained'], ever_strict=first is not None, strict=t['strict'],
                endpoint_loss_if_reached=t['endpoint_strict_loss'], strict20_if_followed=t['strict20'],
                relaxed=t['relaxed'], extra_close=p['extra_close'], regrasp=p['regrasp'],
                other_run3=t['other_run3'], minimal_collateral=p['collateral']['minimal_effect'], **q)


def outcomes(rows):
    values = [outcome(r) for r in rows]
    if not values:
        return None
    counts = {}
    for key in values[0]:
        xs = [v[key] for v in values if v[key] is not None]
        need(all(type(x) is bool for x in xs), 'non-binary event')
        counts[key] = ratio(sum(xs), len(xs))
    counts['first_grasp_tick'] = distribution(r['physical']['process']['terminal']['grasp_first'] for r in rows)
    counts['first_strict_tick'] = distribution(r['physical']['process']['terminal']['strict_first'] for r in rows)
    return counts


def costs(rows):
    clocks = [r['online']['clock']['full'] for r in rows]
    return dict(episodes=len(rows), steps=sum(c['ticks'] for c in clocks),
                requests=sum(c['complete_calls'] for c in clocks),
                **{k:round(math.fsum(c[k] for c in clocks), 6)
                   for k in ('wall_s', 'sim_s', 'blocked_s', 'wall_minus_sim_s')})


def table(a, b):
    need(len(a) == len(b) and all(type(x) is bool for x in a+b), 'bad comparison')
    bins = Counter(zip(a, b))
    return dict(pairs=len(a), both=bins[True, True], lost=bins[True, False], gained=bins[False, True],
                neither=bins[False, False], clean=ratio(sum(a), len(a)), perturbed=ratio(sum(b), len(b)))


def panel(rows, *, effect_keys=('max_j2_mrad','max_target_mm','first_changed_after_window')):
    valid = [r for r in rows if r['effect']['status'] == 'eligible']
    refs = [references()[r['job']['reference_index']][1] for r in valid]
    comparisons = {k:table([outcome(r)[k] for r in refs], [outcome(r)[k] for r in valid])
                   for k in ('strict', 'tolerant', 'grasp', 'ever_strict', 'other_run3')}
    by_goal = {}
    for goal in sorted({r['job']['goal'] for r in rows}):
        pairs = [(outcome(a),outcome(b)) for a,b in zip(refs,valid) if b['job']['goal']==goal]
        by_goal[goal] = {k:table([a[k] for a,b in pairs], [b[k] for a,b in pairs])
                         for k in ('strict','tolerant')}
    return dict(dispatched=len(rows), eligible=len(valid), invalid=len(rows)-len(valid),
                reasons=dict(Counter(x for r in rows for x in r['effect']['reasons'])),
                all_dispatch_cost=costs(rows),
                eligible_effect={k:distribution(r['effect'][k] for r in valid)
                                 for k in effect_keys},
                clean=outcomes(refs), perturbed=outcomes(valid), matched=comparisons, by_goal=by_goal)


def validate(name, rows):
    roster = PARTS[name]
    need(len(rows)==len(roster), 'incomplete '+name)
    controls = cl.control_ledger()['rows']
    for i, row in zip(roster,rows,strict=True):
        job = locked()['jobs'][i]
        cl.check(row,job,controls[job['reference_index']])
        need(row['online']['changed_queries']==row['online']['changed_frames']==[], 'nonphysical perturbation')
        outcome(row)
    if name=='development':
        cl.development_gate(rows)
    return rows


def export(name, folder):
    path = HERE/(name+'.json.gz')
    need(not path.exists(), 'published panel exists')
    if name=='other_starts':
        validate('development', read(HERE/'development.json.gz'))
    rows = validate(name,[read(folder/f'{i:02d}.json.gz') for i in PARTS[name]])
    need(not any(text in encode(rows) for text in (b'/data/',b'/home/',b'\\\\',b'http:',b'https:')), 'private paths')
    store(path, rows)


def report(dev_only=False):
    raw, panels, all_rows = {}, {}, []
    for name in PARTS:
        if dev_only and name!='development':
            continue
        path = HERE/(name+'.json.gz')
        raw[name] = sha(path.read_bytes())
        rows = validate(name,read(path))
        panels[name] = {m:panel([r for r in rows if r['job']['mode']==m]) for m in MODES}
        all_rows.extend(rows)
    if not dev_only:
        panels['combined'] = {m:panel([r for r in all_rows if r['job']['mode']==m]) for m in MODES}
    ledger = []
    for r in all_rows:
        ref = references()[r['job']['reference_index']][1]
        ledger.append(dict(**r['job'], **r['effect'], clean=outcome(ref), perturbed=outcome(r)))
    return dict(protocol=PROTOCOL, sources=raw, plan=sha(encode(locked())), control_pin=cl.CONTROL_PIN,
                complete=not dev_only, reused_controls=len({r['reference_key'] for r in ledger}),
                scenes=1, new_cpu_replays=len(all_rows), new_lockstep_cost=costs(all_rows),
                panels=panels, dispatch=ledger)


def check(dev_only=False, write=False):
    doc = report(dev_only)
    path = HERE/('development_card.json' if dev_only else 'card.json')
    if write:
        cl.save(path,doc)
    need(path.read_bytes().replace(b'\r\n',b'\n')==encode(doc)+b'\n','card drift')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path,help='verified receipts named NN.json.gz; publish once')
    ap.add_argument('--dev',action='store_true')
    args = ap.parse_args()
    if args.export:
        export('development' if args.dev else 'other_starts',args.export)
    doc = check(args.dev,bool(args.export))
    print(doc['sources'], doc['new_lockstep_cost'])
    for group,modes in doc['panels'].items():
        for mode,p in modes.items():
            print(group,mode,'eligible',p['eligible'],'/',p['dispatched'],p['reasons'],p['eligible_effect'])
            for k in ('strict','tolerant'):
                print(' ',k,p['matched'][k])
