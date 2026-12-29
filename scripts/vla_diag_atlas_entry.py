"""Build an evaluator-only Atlas policy roster. No grants, simulator calls or scores."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

if __package__:
    from . import vla_diag_atlas_native_kit as kit
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vla_diag_atlas_native_kit as kit

native, gate, need = kit.native, kit.gate, kit.need
PILOT = '4d9f7b34aef4aaa3ca81898fe29245f6f4458b402f61a39b50e492aa7424c672'
FULL = 'a214d9c5ae1ff10519a9673b3e01998e5c733e87719a884a09604b8823936b35'


def inventory(part):
    """Use only records from the published kit, recomputed from both original ledgers."""
    need(part in ('pilot', 'full'), 'unregistered panel')
    summary, files = kit.published(part)
    pin = PILOT if part == 'pilot' else FULL
    need(summary['index_sha256'] == gate.digest(files['index.json']) == pin, 'unknown index')
    index = gate.load(files['index.json'])
    rows = {}
    for entry in index['entries']:
        path = entry['path'] + '/'
        raw = files[path + 'request.json']
        row = gate.load(raw)
        key = row['task']['request_id']
        need(key == entry['request'] and key not in rows and entry['record'] == gate.digest(raw)
             and gate.digest(files[path + 'episode.bddl']) == row['expected']['bddl'], 'unbound job')
        rows[key] = row
    need(len(rows) == (12 if part == 'pilot' else 410), 'missing job')
    return rows


def identity_check(identity):
    need(type(identity) is dict and set(identity) == {'policy', 'adapter', 'reset_seed'}, 'identity')
    for name, fmt in [('policy', r'(?:[a-f0-9]{40}|[a-f0-9]{64})'), ('adapter', r'[a-f0-9]{64}')]:
        need(type(identity[name]) is str and re.fullmatch(fmt, identity[name]), 'invalid ' + name)
    need(type(identity['reset_seed']) is int and 0 <= identity['reset_seed'] < 2**32, 'seed')


def index_keys(roster, identity):
    """Same keys as the original physical panels. No kit name, ordinal or host in the key."""
    identity_check(identity)
    result = {}
    for request, row in roster.items():
        need(request == row['task']['request_id'], 'wrong request')
        result[request] = native.trial_key(row['task'], identity)
    need(len(set(result.values())) == len(roster) > 0, 'duplicate trial')
    return result


def preview(roster, identity, already_claimed):
    """Explicit collision check. Include even failed, partial and unresolved attempts."""
    need(type(already_claimed) in (list, set, tuple, frozenset) and
         all(type(k) is str and re.fullmatch('[a-f0-9]{64}', k) for k in already_claimed), 'claim ledger')
    keys = index_keys(roster, identity)
    conflict = set(keys.values()).intersection(already_claimed)
    need(not conflict, 'already claimed; do not issue this roster')
    return dict(identity=identity, keys=keys, authorized=False, score=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--part', choices=['pilot', 'full'], default='pilot')
    parser.add_argument('--identity', type=Path, required=True)
    parser.add_argument('--claimed', type=Path, required=True)
    args = parser.parse_args()
    doc = preview(inventory(args.part), gate.load(args.identity.read_bytes()), gate.load(args.claimed.read_bytes()))
    print(gate.encode(doc).decode())
