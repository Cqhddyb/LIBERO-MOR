"""Matched recovery and claim changes under a one-word controller-log contrast."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from exam114 import frozen, host, physics, validate
from freeze114 import ARMS, HERE, encode, live, need, parent, sha, write
import card107 as prior

PILOT = 'fa37e79d9882fea216dc269f5b4477b443b3c6ef84e6ee719eb4ede4177bb28b'


def summary(doc):
    schedule, originals = frozen.checked()
    need(set(doc) == {'protocol', 'frozen', 'records', 'gates'} and doc['protocol'] == frozen.PROTOCOL and
         doc['frozen'] == frozen.PIN and schedule == physics.DOC, 'unknown contrast')
    records = doc['records']
    need(len(records) == 64 and set(doc['gates']) == {r['gate'] for r in records}, 'missing observations')
    for key, gate in doc['gates'].items():
        host.verify_gate(gate)
        need(sha(encode(gate)) == key, 'different inference gate')
    need(sha(encode([item['row'] for item in records[:4]])) == PILOT, 'pilot was replaced')
    branches = {k: [] for k in ARMS}
    handles = set()
    for i, (job, item) in enumerate(zip(schedule['jobs'], records, strict=True)):
        group = branches[job['arm']]
        need(job['index'] == len(group)+8, 'wrong order')
        r = validate(i, item, originals[len(group)])
        group.append(r)
        handles.update((r['key'], m['call_id']) for m in item['trace']['model_usage']['by_source']['gateway'])
    need(len(handles) == 128 and len({r['trace']['manifest_sha256'] for r in records}) == 1, 'different process')
    cost = parent.clocks(records)
    need(cost['control_steps'] == 64*280 and cost['model_calls'] == 128, 'incomplete accounting')
    costs = {arm: [r for j, r in zip(schedule['jobs'], records, strict=True) if j['arm'] == arm] for arm in ARMS}
    cost.update(by_arm={a: parent.clocks(v) for a, v in costs.items()}, prefix_ticks=64*240, live_ticks=64*40)
    token_delta = Counter()
    for a, b in zip(*(costs[k] for k in ARMS), strict=True):
        # Only the recovery decision precedes any behavioural difference in the two arms.
        token_delta[str(b['queries'][0]['input_tokens']-a['queries'][0]['input_tokens'])] += 1
    effects = prior.comparisons(originals, *[branches[k] for k in ARMS])
    report = {k: prior.panel(v) for k,v in dict(original=originals, **branches).items()}
    cells = []
    for j, old in enumerate(originals):
        outcomes = {arm:dict(action=live.words(group[j])[2], claim=live.words(group[j])[3], strict=prior.strict(group[j]))
                    for arm, group in dict(original=originals, **branches).items()}
        cells.append(dict(parent=old['key'], init=old['init'], goal=old['goal'], fault=old['fault'], outcomes=outcomes))
    return dict(protocol=frozen.PROTOCOL, frozen=frozen.PIN, ledger=sha(encode(doc)+b'\n'), cost=cost,
                scene_graphs=1, layouts=4, new_autonomous_episodes=0, benchmark_practice=0,
                continuations=64, reused_baselines=32, profiles=report, returned_to_completed=effects,
                recovery_input_token_delta=dict(token_delta), conditions=cells)


def export(source):
    need(not list(source.glob('*.pending')) and len(list(source.glob('*.json'))) == 64, 'unclosed attempt')
    doc = dict(protocol=frozen.PROTOCOL, frozen=frozen.PIN,
               records=[json.loads((source/f'{i:02d}.json').read_bytes()) for i in range(64)],
               gates={p.stem: json.loads(p.read_bytes()) for p in source.glob('*.gate')})
    payload = encode(doc)+b'\n'
    need(not any(k in payload for k in (b'/data/', b'/home/', b'\\', b'http:', b'https:', b'base64')), 'private information')
    report = summary(doc)
    need(not (HERE/'card.json').exists(), 'already exported')
    with (HERE/'branches.json.gz').open('xb') as f:
        f.write(gzip.compress(payload, mtime=0))
    write(HERE/'card.json', report)


def check():
    raw = gzip.decompress((HERE/'branches.json.gz').read_bytes())
    result = summary(json.loads(raw))
    need(result['ledger'] == sha(raw) and encode(result)+b'\n' == (HERE/'card.json').read_bytes().replace(b'\r\n', b'\n'),
         'changed receipt or card')
    return result


def display(result):
    def fmt(r):
        return f"{r['n']}/{r['d']}" if r['d'] else 'NA'
    print('114 | status of the placement call, not the task; 64 conditional continuations')
    for k,v in result['profiles'].items():
        print(k, '| interrupted strict', fmt(v['interrupted']['strict']),
              '| normal retries', fmt(v['recovery']['normal_retries']),
              '| appropriate both', fmt(v['recovery']['appropriate_both']),
              '| verified DONE', fmt(v['reporting']['verified_done']),
              '| false DONE / DONE', fmt(v['reporting']['false_done_among_done']))
    e = result['returned_to_completed']['all']
    print('returned -> completed | action changed', fmt(e['action_changed']),
          '| declaration changed at identical end', fmt(e['same_action_and_end']['changed']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path)
    args = parser.parse_args()
    if args.export:
        export(args.export)
    display(check())
