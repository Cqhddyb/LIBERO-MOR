"""Matched home-start demonstration assignments. No validation path can be emitted here."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from dev_home import DEV, HERE, LAYOUTS, PAIRS, pinned, require
import dev_visibility as exposure

HORIZON = 235
VIEWS_PIN = 'ff21f9fc4cefe44f30a5e34a7ce0ae39801c681e115fbff6f21a9e95ea8a1f62'


def assignments(condition):
    require(condition in ('D0', 'D1'), 'Unknown data contrast')
    result = []
    for task in range(3):
        def order(i):
            return sha256(f'dev-layout-v1:{task}:{i}'.encode('ascii')).hexdigest(), i
        swaps = set(sorted(range(20, 40), key=order)[:10]) if condition == 'D1' else set()
        for i in range(20, 40):
            for letter in 'AB':
                result.append((task, i, LAYOUTS[int(i in swaps)], letter))
    return result


ALL = sorted(set(assignments('D0')) | set(assignments('D1')))


def target_id(key):
    task, i, layout, letter = key
    require(type(task) is int and type(i) is int and tuple(key) in ALL, 'Out of scope')
    return task if letter == 'A' else PAIRS[task]


def directory(key):
    target_id(key)
    return '-'.join(map(str, key))


def digest_file(path):
    require(not path.is_symlink() and path.is_file(), 'Unexpected input file')
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def reference():
    doc = json.loads(pinned(HERE / 'dev_visibility.json', VIEWS_PIN))
    require(doc['summary'] == exposure.summarize(doc['groups']), 'Visibility audit mismatch')
    ref = exposure.baseline()
    return {k: ref[k[0], k[1]][LAYOUTS.index(k[2])]['AB'.index(k[3])][:4] for k in ALL}


def summarize(rows):
    ref = reference()
    require(len(rows) == len(ref) == 180, 'Wrong grid size')
    unique, inputs = {}, {}
    for r in rows:
        key = tuple(r['key'])
        require(set(r) == {'key', 'target', 'handover', 'frames', 'files', 'cpu', 'trace', 'terminal',
                           'state8', 'raw_agrees'}, 'Unexpected demo metadata')
        require(type(r['target']) is int and target_id(key) == r['target'] and key not in unique, 'Duplicate or target')
        require(r['handover'] == ref[key][0] and r['cpu'] is True and r['frames'] == HORIZON, 'Unverified')
        require(set(r['files']) == {'images', 'state', 'action'} and
                all(re.fullmatch('[a-f0-9]{64}', h) for h in [*r['files'].values(), r['trace'], r['terminal'],
                    r['state8']]), 'Checksum')
        require(type(r['raw_agrees']) is bool and r['raw_agrees'] == (r['state8'] == ref[key][3]), 'State contract')
        require(inputs.setdefault(key[:2], r['state8']) == r['state8'], 'Proprioceptive shortcut')
        unique[key] = r
    require(len(inputs) == 60 and set(unique) == set(ALL), 'Source grid')
    conditions = {}
    for d in ('D0', 'D1'):
        keys = assignments(d)
        n = len(keys)
        target = Counter(unique[k]['target'] for k in keys)
        conditions[d] = dict(episodes=n, frames=n * HORIZON, swapped=sum(k[2] == 'swapped' for k in keys),
                             by_target=[target[t] for t in range(3)],
                             unique_action_sequences=len({unique[k]['files']['action'] for k in keys}))
    return dict(schema='dev-teacher-data-v1', exposure_sha256=VIEWS_PIN, groups=len(inputs),
                episodes=len(unique), cpu_exact=len(unique), state8_differs=sum(not r['raw_agrees'] for r in rows),
                conditions=conditions, training_authorized=False, model_evaluated=False)


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report', nargs='?', type=Path, default=HERE / 'dev_corpus.json')
    doc = json.loads(p.parse_args().report.read_bytes())
    summary = summarize(doc['rows'])
    require(summary == doc['summary'], 'Corpus mismatch')
    print(json.dumps(summary, indent=2))
