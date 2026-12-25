"""Descriptive quartet counts for all 26 audited conditions. No new statistical gate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import factor_statistics as fs
from dev_home import HERE, require
from vla_diag_binding import Quartet, by_source, target_changes


def validation_quartets(block):
    arm,seed,step = block['key']
    records = {key:r for key,r in zip(fs.dev_keys(arm),block['dev'],strict=True) if 40 <= key[1] < 50}
    require(len(records) == 120, 'Validation grid')
    data = {}
    for t in range(3):
        for i in range(40,50):
            cells = [records[t,i,layout,letter] for layout in ('original','swapped') for letter in 'AB']
            anchor = (t,i,seed,arm[:2],step)
            data[t,i,seed] = Quartet(tuple(r[0] for r in cells), tuple(r[1] for r in cells), anchor)
    return data


def report(doc):
    path = HERE/'factor_training.json'
    require(fs.digest_file(path) == fs.FIT_PIN, 'Unknown training receipt')
    _, summaries, _ = fs.validate(doc, fs.read(path), fs.FIT_PIN)
    runs = []
    for block,stats in zip(doc['rows'],summaries,strict=True):
        arm,seed,step = block['key']
        panel = by_source(validation_quartets(block))
        for layout in ('original','swapped'):
            legacy = stats['validation'][layout]
            for entry,margin in zip([panel['all'], *(panel['by_source'][str(t)] for t in range(3))],
                                    [legacy['all'], *legacy['per_pair']], strict=True):
                counts = entry['layouts'][layout]['requested']
                require((counts['k'], counts['n']) == (margin['first']['requested'],margin['n']),
                        'Disagreement with registered first-choice totals')
        runs.append(dict(key=[arm,seed,step],run=block['run'],**panel))
    return dict(schema='dev-factor-binding-v1', official=False, attribution='not_identified',
                validation_only=True, training_sha256=fs.FIT_PIN, runs=runs)


def changes(doc):
    """Post hoc, same seed and path only. Neither fitting nor sentinel rows are requests here."""
    from factor_binding_witness import verify_changes
    panel = report(doc)
    groups = {tuple(r['key']): validation_quartets(r) for r in doc['rows'] if r['key'][2]}
    rows = []
    for path in fs.BASELINES:
        for step in fs.BUDGETS:
            by_seed, combined = {}, [{}, {}]
            for seed in fs.SEEDS:
                pair = [groups[path+d,seed,step] for d in ('D0','D1')]
                by_seed[str(seed)] = target_changes(*pair)
                for dest, events in zip(combined, pair, strict=True):
                    dest.update(events)
            require(all(len(items) == 90 for items in combined), 'Dropped or duplicate starts')
            rows.append(dict(path=path, step=step, by_seed=by_seed, combined=target_changes(*combined)))
    result = dict(schema='dev-factor-target-changes-v1', official=False, post_hoc=True,
                  attribution='not_identified', direction='D0-to-D1', comparisons=rows)
    verify_changes(doc, panel, result)
    return result


def render_changes(result):
    from vla_diag_binding import render_changes as matrices
    lines = ['# Do swapped gains and original losses occur on the same request?', '',
             'Post hoc on the development grid, D0 to D1 at the same path and step. Each table covers '
             '30 starts x 2 targets x 3 matched training seeds (180 comparisons, not independent tasks). '
             'This descriptive comparison does not assess fit. Attribution remains '
             '`not_identified`. No pooling across paths or budgets.', '']
    for row in result['comparisons']:
        lines += [f"## {row['path']}, {row['step']} updates", '']
        matrices(lines, row['combined'])
    return '\n'.join(lines)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--projection',type=Path,default=HERE/'factor_projection.json')
    p.add_argument('--changes',action='store_true',help='Post-hoc D0 to D1 matched layout changes')
    p.add_argument('--markdown', action='store_true', help='Display the four paired tables with --changes')
    args = p.parse_args()
    if args.markdown and not args.changes:
        p.error('--markdown requires --changes')
    fn = changes if args.changes else report
    result = fn(fs.read(args.projection))
    if args.markdown:
        print(render_changes(result), end='')
    else:
        print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
