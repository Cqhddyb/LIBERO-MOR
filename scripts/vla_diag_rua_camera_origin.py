"""Audit multi-session camera delivery against an independent host registry. No model calls."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

VERSION = 'rua-camera-origin-v1'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def token(value):
    need(type(value) is str and re.fullmatch(r'[a-zA-Z0-9_.:-]{1,128}', value), 'invalid identifier')
    return value


def digest(value):
    need(type(value) is str and re.fullmatch('[0-9a-f]{64}', value), 'invalid frame commitment')
    return value


def fields(row, keys):
    need(type(row) is dict and row.keys() == set(keys.split()), 'schema mismatch')


def indexed(rows, keys):
    need(type(rows) is list and rows, 'missing rows')
    table = {}
    for row in rows:
        fields(row, keys)
        name = token(row['id'])
        need(name not in table, 'duplicate identifier')
        table[name] = row
    return table


def audit(registry, ledger, pin):
    """IDs are assigned at capture, never rewritten on a cache hit or reset."""
    fields(registry, 'schema captures requests')
    fields(ledger, 'schema registry_sha256 deliveries')
    need(registry['schema'] == ledger['schema'] == VERSION and ledger['registry_sha256'] == digest(pin),
         'unbound ledger')
    captures = indexed(registry['captures'], 'id session camera tick sha256')
    requests = indexed(registry['requests'], 'id packet expected')
    deliveries = indexed(ledger['deliveries'], 'id source sha256')
    need(requests.keys() == deliveries.keys(), 'unmatched delivery')
    for c in captures.values():
        token(c['session'])
        token(c['camera'])
        digest(c['sha256'])
        need(type(c['tick']) is int and c['tick'] >= 0, 'invalid capture tick')
    sessions, rejected, flags = {}, set(), Counter()
    violations = []
    for rid, request in requests.items():
        packet, expected = token(request['packet']), token(request['expected'])
        delivery = deliveries[rid]
        source = token(delivery['source'])
        need(expected in captures and source in captures, 'unrecorded capture')
        ref, actual = captures[expected], captures[source]
        need(sessions.setdefault(packet, ref['session']) == ref['session'], 'reference crosses sessions')
        need(digest(delivery['sha256']) == actual['sha256'], 'receipt does not match source')
        if source != expected:
            rejected.add(packet)
            reasons = [k for k in ('session', 'camera', 'tick', 'sha256') if actual[k] != ref[k]]
            flags.update(reasons)
            violations.append(dict(request=rid, packet=packet, different=reasons or ['capture_id']))
    n = len(requests)
    return dict(schema=VERSION, registry_sha256=pin, slots=n, packets=len(sessions),
                wrong_origin=len(violations), wrong_session=flags['session'], wrong_camera=flags['camera'],
                wrong_tick=flags['tick'], different_content=flags['sha256'],
                same_content_wrong_origin=len(violations)-flags['sha256'],
                rejected_packets=len(rejected), accepted_packets=len(sessions)-len(rejected),
                eligible=not rejected, violations=violations)


def unique(pairs):
    value = dict(pairs)
    need(len(value) == len(pairs), 'duplicate JSON key')
    return value


def checked(path, seal):
    data = path.read_bytes()
    need(sha256(data).hexdigest() == digest(seal), 'changed evidence')
    return json.loads(data, object_pairs_hook=unique)


def configure(parser):
    parser.add_argument('registry', type=Path, help='trusted capture and request log')
    parser.add_argument('pin', help='registry file SHA-256')
    parser.add_argument('ledger', type=Path, help='receiver log preserving capture IDs')
    parser.add_argument('seal', help='receiver file SHA-256')
    parser.add_argument('--require-clean', action='store_true', help='exit 2 on any wrong origin')


def run(args):
    result = audit(checked(args.registry, args.pin), checked(args.ledger, args.seal), args.pin)
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    if args.require_clean and not result['eligible']:
        raise SystemExit(2)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    configure(cli)
    run(cli.parse_args())
