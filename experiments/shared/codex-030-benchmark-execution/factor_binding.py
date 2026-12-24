"""Descriptive quartet counts for all 26 audited conditions. No new statistical gate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import factor_statistics as fs
from dev_home import HERE, require
from vla_diag_binding import Quartet, by_source


def report(doc):
    path = HERE/'factor_training.json'
    require(fs.digest_file(path) == fs.FIT_PIN, 'Unknown training receipt')
    _, summaries, _ = fs.validate(doc, fs.read(path), fs.FIT_PIN)
    runs = []
    for block,stats in zip(doc['rows'],summaries,strict=True):
        arm,seed,step = block['key']
        records = {key:r for key,r in zip(fs.dev_keys(arm),block['dev'],strict=True) if 40 <= key[1] < 50}
        require(len(records) == 120, 'Validation grid')
        data = {}
        for t in range(3):
            for i in range(40,50):
                cells = [records[t,i,layout,letter] for layout in ('original','swapped') for letter in 'AB']
                data[t,i] = Quartet(tuple(r[0] for r in cells), tuple(r[1] for r in cells), (t,i))
        panel = by_source(data)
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


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--projection',type=Path,default=HERE/'factor_projection.json')
    args = p.parse_args()
    print(json.dumps(report(fs.read(args.projection)),indent=2,sort_keys=True,allow_nan=False))
