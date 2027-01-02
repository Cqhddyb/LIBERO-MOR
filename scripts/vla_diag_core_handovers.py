"""Check exact post-settling Core handovers before attributing a paired difference.

The equivalence classes in this report contain neither states nor digests.
Labels are local to one starting slot and layout; they are not similarity scores.
"""
import argparse
from itertools import combinations
import json
from pathlib import Path
import re
import sys


def require(ok, why):
    if not ok:
        raise ValueError(why)


def classes(layouts, columns):
    """Assign consecutive integer IDs at first occurrence in each separate layout."""
    require(layouts and columns and all(len(c) == len(layouts) for c in columns), 'shape')
    seen, out = {}, []
    for seq in columns:
        row = []
        for layout, value in zip(layouts, seq):
            if value is None:
                row.append(None)
                continue
            require(type(value) is str and re.fullmatch('[0-9a-f]{64}', value), 'handover format')
            table = seen.setdefault(layout, {})
            row.append(table.setdefault(value, len(table)))
        out.append(row)
    return out


def layouts(episodes):
    registry = {}
    groups = []
    for e in episodes:
        key = (e['pair_group_id'], e['c1_mode'])
        groups.append(registry.setdefault(key, len(registry)))
    require(len(episodes) == 560 and len(registry) == 155, 'layout inventory changed')
    return groups


def checked(groups, columns, masks):
    """Re-encode classes to catch relabeling, illegal NC and noncanonical label sequences."""
    require(len(columns) == len(masks) and len(columns) > 0, 'participant count')
    for row, applicable in zip(columns, masks, strict=True):
        require(len(row) == len(groups) == len(applicable), 'row shape')
        for x, yes in zip(row, applicable, strict=True):
            require(type(yes) is bool and ((type(x) is int and 0 <= x < len(columns)*len(groups))
                                           if yes else x is None), 'missing or inapplicable label')
    raw = [[None if x is None else f'{x:064x}' for x in row] for row in columns]
    require(columns == classes(groups, raw), 'noncanonical classes')


def block(rows, indices):
    shared = [i for i in indices if all(r[i] is not None for r in rows)]
    conflicts = [i for i in shared if len({r[i] for r in rows}) > 1]
    return dict(shared=len(shared), equal=len(shared)-len(conflicts),
                status='unavailable' if not shared else 'mismatch' if conflicts else 'match')


def study(episodes, named, masks):
    groups = layouts(episodes)
    require(list(named) == list(masks) and len(named) >= 2, 'need two or more distinct participants')
    checked(groups, list(named.values()), list(masks.values()))
    probes = {e['probe'] for e in episodes}
    tests = {p: [i for i,e in enumerate(episodes) if e['probe']==p] for p in sorted(probes)}
    by_layout = {}
    for i, k in enumerate(groups):
        by_layout.setdefault(k, []).append(i)
    consistency = {}
    for name, row in named.items():
        repeated = [[i for i in ids if row[i] is not None] for ids in by_layout.values()]
        repeated = [ids for ids in repeated if len(ids) > 1]
        bad = [ids for ids in repeated if len({row[i] for i in ids}) > 1]
        consistency[name] = dict(applicable=sum(v is not None for v in row), repeated_layouts=len(repeated),
                                 consistent=len(repeated)-len(bad), conflicting_positions=bad)

    def compare(names):
        rows = [named[n] for n in names]
        return dict(participants=list(names), overall=block(rows, range(len(episodes))),
                    by_probe={p:block(rows, ids) for p,ids in tests.items()})

    return dict(schema='vla-diag-core-handover-classes-v1', within=consistency, all=compare(named),
                pairs=[compare(pair) for pair in combinations(named, 2)])


def read_runs(paths):
    # Import only for real local submissions. validate via the original self-check.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vla_diag_core_overlap as overlap
    from vla_diag_compare import verified
    episodes = overlap.manifest()
    digests, masks, ledgers = {}, {}, set()
    for path in paths:
        card, rows = verified(path)
        overlap.from_verified(card, rows)
        name = card['card_sha256']
        ledger = card['provenance']['ledger_sha256']
        require(name not in digests and ledger not in ledgers, 'duplicate card or ledger')
        ledgers.add(ledger)
        by_id = {x['episode_id']: x['handover_state_sha256'] for x in rows}
        digests[name] = [by_id.get(e['episode_id']) for e in episodes]
        masks[name] = [e['episode_id'] in by_id for e in episodes]
    vectors = classes(layouts(episodes), list(digests.values()))
    named = dict(zip(digests, vectors, strict=True))
    return dict(study(episodes, named, masks), classes=named, order=list(named),
                manifest=overlap.core.MANIFEST_HASH, official=False)


def display(doc):
    lines = ['Equal settled-state digests / mutually applicable Core positions; no scores.']
    for name, check in doc['within'].items():
        lines.append(f"{name[:12]}: {check['consistent']}/{check['repeated_layouts']} repeated layouts consistent")
    for p in [doc['all'], *(doc['pairs'] if len(doc['pairs']) > 1 else [])]:
        clean, total = p['by_probe']['s0'], p['overall']
        label = ' + '.join(n[:12] for n in p['participants'])
        lines.append(f"{label}: clean {clean['equal']}/{clean['shared']}; "
                     f"all {total['equal']}/{total['shared']} ({total['status']})")
    return '\n'.join(lines)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, nargs='+', required=True, help='at least two full Core self-checks')
    cli.add_argument('--text', action='store_true')
    cli.add_argument('--require-match', action='store_true', help='exit 2 on mismatch within or across runs')
    args = cli.parse_args()
    if len(args.out) < 2:
        cli.error('at least two runs are required')
    result = read_runs(args.out)
    print(display(result) if args.text else json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
    if args.require_match and (any(rec['conflicting_positions'] for rec in result['within'].values()) or
                               any(p['overall']['status'] != 'match' for p in result['pairs'])):
        sys.exit(2)
