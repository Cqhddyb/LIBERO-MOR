"""Recount only the sealed native complement, using Python 3.10+ with no dependencies."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coverage245 as inventory
from independent245 import BLOCKS, HERE, PLAN, check, pin, read, require, roster
from summary245 import complete

CHAIN = 'ff22fc36a5f44bf9e19f141d115722b73ed37201533c9c137a09d1bf4237a8d9'


def contrast(ids, observations, margins):
    """Pair by request, not by overall counts or by a short goal label."""
    require(len(set(ids)) == len(ids) and all(i ^ 1 in ids for i in ids), 'partial or repeated start')
    counts = {'both': 0, 'molmo_only': 0, 'tbd_only': 0, 'neither': 0}
    for i in ids:
        a, b = (observations[key][i]['event']['strict'] for key in ('molmo', 'tbd'))
        require(type(a) is type(b) is bool, 'unobserved strict endpoint')
        cell = ('both' if b else 'molmo_only') if a else ('tbd_only' if b else 'neither')
        counts[cell] += 1
    for name in BLOCKS:
        row = margins[name]
        require(row['requests'] == len(ids) == row['strict']['n']
                and counts['both'] + counts[name + '_only'] == row['strict']['yes'], 'inconsistent margins')
    return counts


def recount(root=HERE):
    n, chain, verified = inventory.accepted(root, CHAIN)
    require(n == 16 and chain == CHAIN, 'unreleased panel')
    doc = roster()
    require(pin(read(root/'plan.json')) == PLAN, 'wrong local roster')
    rows = doc['rows']
    require(len({r['semantic'] for r in rows}) == 164, 'changed semantic coverage')
    observations = {k: {} for k in BLOCKS}
    groups = defaultdict(list)
    for i, ref in enumerate(rows):
        for name in ('all', ref['layer'], ref['layer'] + ':' + ref['arena']):
            groups[name].append(i)
        for model in BLOCKS:
            row = verified[model][i]
            observations[model][i] = dict(request=row['ticket']['request'], key=row['ticket']['key'],
                                          event=check(doc, model, i, row), clock=row['online']['clock']['full'])
    panels = complete(rows, observations)
    pairs = {name: contrast(ids, observations, {k: panels[k][name] for k in BLOCKS})
             for name, ids in groups.items()}
    return dict(schema='atlas-native-complement-v1', chain=chain, plan=PLAN,
                requests_per_policy=len(rows), shared_starts=len(groups['all']) // 2,
                distinct_conjunctions=len({r['semantic'] for r in rows}),
                queries={k: sum(len(x['inputs']) for x in verified[k].values()) for k in BLOCKS},
                strict_by_request=pairs, policies=panels)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', type=Path, help='require exact agreement with a published card')
    args = parser.parse_args()
    result = recount()
    if args.check:
        require(pin(read(args.check)) == pin(result), 'card differs from verified panel')
        print(pin(result))
    else:
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2))
