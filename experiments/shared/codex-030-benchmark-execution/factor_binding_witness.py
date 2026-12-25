"""12b: independently recount the validation-only binding table, not the physics."""
from __future__ import annotations

import argparse
from itertools import product
import json
from pathlib import Path
import re
import sys

from core_recount import check_cells, check_target_changes, layout_sets
from factor_witness import FIELDS, FITS, HERE, LAYOUTS, canonical, check, controls, references


def checked_events(doc, panel):
    refs, _ = references()
    check(set(doc) == {'schema', 'fields', 'training_sha256', 'rows'} and
          doc['schema'] == 'dev-factor-projection-v1' and doc['fields'] == FIELDS and
          doc['training_sha256'] == FITS, 'binding projection')
    header = dict(schema='dev-factor-binding-v1', training_sha256=FITS, attribution='not_identified',
                  official=False, validation_only=True)
    check(canonical({k: v for k, v in panel.items() if k != 'runs'}) == canonical(header),
          'binding interpretation')
    check(len(doc['rows']) == len(panel['runs']) == len(refs) == 26, 'binding blocks')
    validation = set(product(range(3), range(40, 50), LAYOUTS, 'AB'))
    starts = {(str(t), i) for t, i, _, _ in validation}
    requests = {layout: [(layout, x) for x in 'AB'] for layout in LAYOUTS}
    seen, events = set(), {}
    for key, raw, saved in zip(refs, doc['rows'], panel['runs'], strict=True):
        arm, _, step = key
        check(set(raw) == {'key', 'run', 'weights', 'dev', 'clean'} and
              set(saved) == {'key', 'run', 'all', 'by_source'} and
              canonical(key) == canonical(raw['key']) == canonical(saved['key']) and
              raw['weights'] == refs[key][0] and re.fullmatch('[0-9a-f]{64}', raw['run']) and
              raw['run'] == saved['run'] and raw['run'] not in seen, 'binding identity')
        seen.add(raw['run'])
        # 07e's independently reconstructed sorted keys interleave fit and validation
        # within each source. Never slice the first 120 records or pool the two grids.
        fit = controls(arm[2:]) if step else controls('D0') | controls('D1')
        check(len(raw['dev']) == (132 if step else 138) and len(raw['clean']) == 20,
              'binding row count')
        groups = {cell: {} for cell in product(LAYOUTS, 'AB')}
        for k, values in zip(sorted(validation | fit), raw['dev'], strict=True):
            if k not in validation:
                continue
            t, i, layout, target = k
            first, strict = values[:2]
            check(len(values) == len(FIELDS) and first in ('A', 'B', 'none', 'other') and
                  type(strict) is bool, 'binding events')
            groups[layout, target][str(t), i] = dict(target=target, strict=strict,
                first_grasp_instance=None if first == 'none' else first)
        check(all(g.keys() == starts for g in groups.values()), 'binding validation grid')
        sets = layout_sets(groups, starts, requests)
        check_cells(saved, sets, [10]*3)
        events[key] = sets[-1]
    return events


def verify(doc, panel):
    events = checked_events(doc, panel)
    return dict(blocks=len(events), validation_requests=sum(len(e)*2 for e in events.values()),
                quartets_per_block=30, sources_per_block=3, arithmetic_only=True)


def verify_changes(doc, panel, result):
    events = checked_events(doc, panel)
    expected = list(product(('A0','A1'), (450,1200)))
    check(result['attribution'] == 'not_identified' and result['official'] is False and
          result['post_hoc'] is True and result['direction'] == 'D0-to-D1', 'changes interpretation')
    for (path, step), row in zip(expected, result['comparisons'], strict=True):
        check((row['path'], row['step']) == (path, step) and
              set(row['by_seed']) == {'60701','60702','60703'}, 'changes grid')
        pooled = [{}, {}]
        for seed in (60701,60702,60703):
            pair = [events[path+d,seed,step] for d in ('D0','D1')]
            check_target_changes(*pair, row['by_seed'][str(seed)])
            for target, source in zip(pooled, pair, strict=True):
                for ((task, start), letter), values in source.items():
                    target[(task, start, seed), letter] = values
        check_target_changes(*pooled, row['combined'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--projection', type=Path, default=HERE/'factor_projection.json')
    p.add_argument('--report', type=Path, help='Binding JSON, defaults to standard input')
    args = p.parse_args()
    doc = json.loads(args.projection.read_bytes())
    panel = json.loads(args.report.read_bytes() if args.report else sys.stdin.buffer.read())
    print(json.dumps(verify(doc, panel), sort_keys=True, allow_nan=False))
