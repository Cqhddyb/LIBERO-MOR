"""Extract only approved records; recompute decisions before accepting a card."""
from __future__ import annotations

import argparse
import gzip
from pathlib import Path

from plan250 import HERE, PROFILES, bundles, core, digest, encode, need, prepare, read, save, task, verify

PLAN = '7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f'


def extract(plan, panels):
    need(encode(prepare(panels, PROFILES)[0]) == encode(plan), 'wrong evidence parent')
    keys = task.validate_plan(plan, PLAN)
    values = {}
    for index, side in enumerate(panels):
        for config, pin, results in side:
            lookup = core.index(config, pin)
            for entry in results['rows']:
                row = entry['result']
                key = row['key']
                if key not in keys:
                    continue
                t, n, proof = lookup[key]
                need(key not in values and n == 280 and proof['profile'] == PROFILES[index], 'unapproved trial')
                f = core.validate(t, n, proof, row, config)
                wall, sim, wait, _ = f['full']
                calls = row['online']['clock']['full']['complete_calls']
                # Pinned MuJoCo time difference, not exact equality to an ideal rational.
                need(sim == 14.000000000001844 and round(sim*1e9) == 14_000_000_000 and
                     calls == (24,28)[index], 'unexpected lockstep clock')
                values[key] = {k:f[k] for k in (*task.FLAGS,'strict20')}
                values[key].update(calls=calls, wall_ns=round(wall*1e9), blocked_ns=round(wait*1e9))
    need(values.keys() == keys, 'incomplete physical alternatives')
    return dict(plan=PLAN, outcomes=values)


def run(folder, out, freeze):
    plan = read(HERE/'plan.json')
    need(verify(plan)['plan'] == PLAN, 'unexpected plan')
    data = extract(plan, bundles(folder))
    args = plan, PLAN, data, digest(data)
    decisions = task.decisions(*args)
    need(all(sum(row['source_discordant'] for row in route[d]) > 0
             for route in decisions['routes'] for d in task.DIRECTIONS), 'no positive control')
    ledger, release = out/'outcomes.json.gz', out/'choices.json'
    if freeze:
        need(not any(p.exists() for p in (ledger,release)), 'do not replace a release')
        with ledger.open('xb') as f:
            f.write(gzip.compress(encode(data)+b'\n', mtime=0))
        save(release, decisions)
    need(encode(read(ledger)) == encode(data) and encode(read(release)) == encode(decisions), 'receipt mismatch')
    print('evidence', digest(data), 'decisions', digest(decisions))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path)
    ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--out', type=Path, default=HERE)
    a = ap.parse_args()
    run(a.folder, a.out, a.freeze)
