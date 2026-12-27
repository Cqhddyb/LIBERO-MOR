"""Replay-free recount of fixed-action parity and timing, never a policy ranking."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from statistics import median

from parity112 import ARMS, HERE, PIN, PROTOCOL, encode, live, need, parents, schedule, sha, validate
from vla_diag_rua_completion import completion

PILOT = '62e00e26f29c6a60b06b9d4c5f8942cb86d15fad1570453842b5d568f5fd5ae4'


def summarize(records):
    rows = parents()
    plan = schedule(rows)
    need(len(records) == len(plan) and sha(b''.join(encode(x)+b'\n' for x in records[:4])) == PILOT,
         'incomplete panel or changed pilot')
    groups = {k: [] for k in ARMS}
    for job, r in zip(plan, records, strict=True):
        validate(job, rows[job['index']], r)
        groups[job['arm']].append(r)
    results = {}
    fields = ('steps', 'requests', 'hits', 'captures', 'renders')
    for name, group in groups.items():
        need([r['job']['parent'] for r in group] == [r['key'] for r in rows], 'mispaired parents')
        counts = {k: sum(r[k] for r in group) for k in fields}
        events = [e for r in group for e in r['grants']]
        results[name] = dict(**counts, episodes=len(group), grants=len(events), returns=sum(e['returned'] for e in events),
                             elapsed_ns={k: sum(r['timing_ns'][k] for r in group) for k in ('wall','read','tail')})
    totals = {k: sum(v[k] for v in results.values()) for k in (*fields, 'grants', 'returns')}
    # The unit is a parent tape and an ownership mode. Don't duplicate parent outcomes.
    effects = {}
    for timer in ('read', 'wall'):
        pairs = []
        for mode in ('direct', 'hybrid'):
            for a, b in zip(groups[mode+'_repeat'], groups[mode+'_cache'], strict=True):
                old, new = a['timing_ns'][timer], b['timing_ns'][timer]
                pairs.append((old, new))
        effects[timer] = dict(pairs=len(pairs), cache_faster=sum(b < a for a, b in pairs),
                              median_paired_reduction=median(1-b/a for a, b in pairs),
                              repeated_ns=sum(a for a, b in pairs), cached_ns=sum(b for a, b in pairs))
    claims = completion((row['physical']['process']['terminal']['strict'], live.words(row)[3]) for row in rows)
    return dict(protocol=PROTOCOL, parent_archive=PIN, ledger=sha(b''.join(encode(x)+b'\n' for x in records)),
                independent_parent_keys=len(rows), layouts=1, physical_replays=len(plan), new_model_calls=0,
                new_policy_trials=0, parent_declarations=claims, arms=results, totals=totals, cache_vs_repeat=effects)


def export(source):
    need(len(list(source.glob('*.json'))) == 32, 'expected exactly 32 records')
    docs = [json.loads((source/f'{i:02d}.json').read_bytes()) for i in range(32)]
    result = summarize(docs)
    raw = b''.join(encode(x)+b'\n' for x in docs)
    need(not (HERE/'card.json').exists(), 'card already exists')
    with (HERE/'replays.jsonl.gz').open('xb') as out:
        out.write(gzip.compress(raw, mtime=0))
    live.save(HERE/'card.json', result)


def check():
    data = gzip.decompress((HERE/'replays.jsonl.gz').read_bytes())
    result = summarize([json.loads(line) for line in data.splitlines()])
    need(sha(data) == result['ledger'] and (HERE/'card.json').read_bytes().replace(b'\r\n', b'\n') == encode(result)+b'\n',
         'changed receipt or score')
    return result


def display(report):
    v = report['totals']
    print(f"112 | {report['physical_replays']} fixed-action replays, {report['independent_parent_keys']} parent keys, "
          f"{v['steps']} ticks | {v['returns']}/{v['grants']} hand-backs | no new model trials")
    for key, r in report['cache_vs_repeat'].items():
        print(f"{key} | cache faster {r['cache_faster']}/{r['pairs']} | "
              f"median paired reduction {r['median_paired_reduction']:.1%}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path)
    args = parser.parse_args()
    if args.export:
        export(args.export)
    display(check())
