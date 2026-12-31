"""Rebuild the matched-path card from the original public receipts, once per trial."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT/'codex-278-atlas-outcome-coverage'
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_atlas_repeat_paths as paths
from vla_diag_atlas_outcomes import read, encode, pin, require

PLAN = '4c572ffe7338d5bd293e898eade8fc927115579da34744743e27577789dd9f54'
EVENTS = '34b865a29b442a2c5ea99ea5c4ac373f60f4ea9a7c3c2707beefcd9d5eae7590'
ARCHIVES = {
    '172-atlas-component-controls': 6,
    '174-atlas-molmo-components': 8,
    '177-atlas-workspace-complement': 8,
    '182-atlas-molmo-workspaces': 8,
    '190-atlas-low-policy-panel': 6,
    '191-atlas-low-second-policy': 6,
}


def archive():
    # 110 reused four controls from 031. They are stored only in 031.
    for r in read(ROOT/'codex-031-atlas/native_table.json')['rows']:
        if r['condition'] == 'clean':
            yield r
    ws = ROOT/'codex-110-atlas-four-workspaces'
    yield read(ws/'first.json')
    for layer in ('reference', 'alternate'):
        yield from read(ws/(layer+'.json.gz'))['rows']
    for name, size in ARCHIVES.items():
        d = ROOT/('codex-'+name)
        for part in ['pilot.json']+[f'shard{s}.json.gz' for s in range(size)]:
            for item in read(d/part):
                yield item['result']


def inputs():
    design, log = read(BASE/'plan.json.gz'), read(BASE/'events.json.gz')
    require(pin(design) == PLAN and pin(log) == EVENTS and set(design['peers']) == {'molmo','tbd'},
            'changed input archive')
    return design, log


def singles():
    plan, log = inputs()
    # Only 72 of the 96 early controls have a matched second policy.
    ids = {r['request_id'] for r in plan['requests'] if len(r['predicates']) == 1}
    keys = {e['key'] for group in log['observations'].values() for e in group if e['request'] in ids}
    extra, seen = set(), set()
    for i, row in enumerate(archive()):
        n = row['physical']['process']['terminal']['horizon']
        require(n in (280, 560), 'unknown horizon')
        if n == 280:
            k = row['key']
            require(k not in seen, 'duplicate raw control')
            seen.add(k)
            if k not in keys:
                require(i < 96, 'unregistered addition to matched panels')
                extra.add(k)
            else:
                yield row
    require(len(extra) == 24 and seen == keys | extra, 'changed unmatched controls or missing trials')


def rebuild():
    design, log = inputs()
    card = paths.score(design, PLAN, log, EVENTS, singles())
    n = card['denominators']
    require((n['requests'],n['excluded_joint'],n['goals']) == (820,674,30), 'changed panel')
    return card


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    card = rebuild()
    stored = HERE/'card.json'
    if args.write:
        with stored.open('xb') as f:
            f.write(encode(card)+b'\n')
    require(encode(card) == encode(read(stored)), 'recount disagrees with published card')
    paths.display(card)
