"""Report-only hand-back and clock accounting. No imports from the participant or scorer."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

PARENTS = {
    '8B': '86565b1241432be2df9ad5756d0a6d3ca5da2020ac79ed1736eae5194dec10ff',
    '2B': 'c0fe8569cbac02f0ffbc3a8cfe39ef4101ad5bc6b9651c1dfd0e21712ee6870d',
}
STAGES = ('load_and_gate', 'relay_setup', 'host_and_prefixes', 'online_including_setup',
          'peer_exit', 'independent_replay', 'seal_and_close')
SUMMARY = ('schema participant parent block plan receipt ledger worker positions grants '
           'ticks sim_ns control_wall_ns wait_ns calls intervals_ns participant_score').split()
SIZE = 16
BLOCKS = 40
TICK_NS = 50_000_000


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names), 'missing or unexpected field')


def pin(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def read(path):
    def unique(items):
        require(len(dict(items)) == len(items), 'repeated field')
        return dict(items)

    require(not path.is_symlink() and not path.parent.is_symlink() and path.is_file()
            and path.stat().st_size <= 65536, 'missing, linked or oversized report')
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def digest(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{64}', value) is not None


def check_index(doc, seal):
    fields(doc, ['schema', 'participant', 'parent', 'blocks'])
    require(pin(doc) == seal and doc['schema'] == 'rua-accounting-prefix-v1', 'wrong accounting seal')
    name = doc['participant']
    require(type(name) is str and name in PARENTS and PARENTS[name] == doc['parent'], 'foreign enrollment')
    items = doc['blocks']
    require(type(items) is list and 1 <= len(items) <= BLOCKS, 'empty or oversized prefix')
    for i, item in enumerate(items):
        fields(item, ['block', 'plan', 'receipt', 'report'])
        require(type(item['block']) is int and item['block'] == i, 'not a contiguous prefix from zero')
    for key in ('plan', 'receipt', 'report'):
        ids = [x[key] for x in items]
        require(all(map(digest, ids)) and len(set(ids)) == len(ids), 'invalid or reused '+key)
    return name


def check_block(row, name, item):
    fields(row, SUMMARY)
    require(pin(row) == item['report'] and row['schema'] == 'tabletop-block-verified-v1'
            and row['participant'] == name and row['parent'] == PARENTS[name]
            and row['participant_score'] is None and type(row['block']) is int
            and all(row[k] == item[k] for k in ('block', 'plan', 'receipt'))
            and all(digest(row[k]) for k in ('worker', 'ledger')), 'unexpected block, identity or score')
    n = row['positions']
    g, c, t = row['grants'], row['calls'], row['intervals_ns']
    fields(g, ('positions maximum_blocks first_invalid second_invalid unissued_after_invalid '
               'issued returned_on_tick by_boundary complete_paths').split())
    fields(c, 'count distinct repeat exchange_ns service_within_exchange_ns pure_compute_ns'.split())
    fields(t, STAGES)
    for obj in (g, c):
        require(all(type(v) is int and v >= 0 for k, v in obj.items()
                    if k not in ('by_boundary', 'pure_compute_ns')), 'negative or mistyped count')
    require(all(type(v) is int and v > 0 for v in [n, row['ticks'], row['sim_ns'],
            row['control_wall_ns'], row['wait_ns'], *t.values()]), 'invalid clock or position count')
    first, second = g['first_invalid'], g['second_invalid']
    boundaries = [n, n-first, n-first-second]
    due = sum(boundaries)
    require(n == SIZE == g['positions'] and min(boundaries) >= 0 and g['maximum_blocks'] == 3*n
            and pin(g['by_boundary']) == pin(boundaries) and g['complete_paths'] == boundaries[-1]
            and g['unissued_after_invalid'] == 2*first+second and g['issued'] == g['returned_on_tick'] == due
            and row['ticks'] == 280*due and row['sim_ns'] == row['ticks']*TICK_NS,
            'lost hand-back, excess dispatch or simulated time mismatch')
    # Two calls in the first question; only a valid first response reaches the third call.
    require(c['count'] == 3*n-first == c['distinct']+c['repeat'] and 0 < c['distinct']
            and c['pure_compute_ns'] is None, 'inconsistent service calls or unsupported compute attribution')
    require(0 < c['service_within_exchange_ns'] <= c['exchange_ns'] <= row['wait_ns']
            <= row['control_wall_ns'] <= t['online_including_setup'], 'inconsistent nested clocks')


def account(doc, seal, reports):
    """A submitted prefix cannot select a different baseline or omit a registered block."""
    name = check_index(doc, seal)
    require(type(reports) is list and len(reports) == len(doc['blocks']), 'incomplete declared prefix')
    for row, item in zip(reports, doc['blocks'], strict=True):
        check_block(row, name, item)
    for key in ('ledger', 'worker'):
        require(len({r[key] for r in reports}) == len(reports), 'repeated evidence')
    stages = {k: sum(r['intervals_ns'][k] for r in reports) for k in STAGES}
    grants = {k: sum(r['grants'][k] for r in reports) for k in reports[0]['grants'] if k != 'by_boundary'}
    grants['by_boundary'] = [sum(r['grants']['by_boundary'][i] for r in reports) for i in range(3)]
    calls = {k: sum(r['calls'][k] for r in reports) for k in ('count', 'exchange_ns', 'service_within_exchange_ns')}
    calls['within_block_repeats'] = sum(r['calls']['repeat'] for r in reports)
    calls['pure_compute_ns'] = None
    ticks = sum(r['ticks'] for r in reports)
    wall = sum(r['control_wall_ns'] for r in reports)
    wait = sum(r['wait_ns'] for r in reports)
    sim = ticks*TICK_NS
    online = stages['online_including_setup']
    manager = sum(stages.values())
    service, exchange = calls['service_within_exchange_ns'], calls['exchange_ns']
    pieces = dict(service=service, exchange_excluding_service=exchange-service, wait_outside_exchange=wait-exchange,
                  control_outside_wait=wall-wait, online_outside_control=online-wall,
                  independent_replay=stages['independent_replay'],
                  other_management=manager-online-stages['independent_replay'])
    require(sum(pieces.values()) == manager and min(pieces.values()) >= 0, 'overlap or gap')
    # Use the ratio of summed clocks, not the mean of blockwise speed ratios.
    def clock(ns):
        return dict(ns=ns, wall_minus_sim_ns=ns-sim, sim_per_wall=sim/ns)
    clocks = dict(control=clock(wall), online_including_setup=clock(online),
                  manager_including_verification=clock(manager))
    return dict(schema='rua-clock-accounting-v1', participant=name, seal=seal, verified_blocks=len(reports),
                planned_blocks=BLOCKS, planned_positions=SIZE*BLOCKS, grants=grants, calls=calls,
                ticks=ticks, sim_ns=sim, wait_ns=wait, intervals_ns=stages, disjoint_ns=pieces,
                wall=clocks, score=None)


def inspect(root, doc, seal):
    name = check_index(doc, seal)
    return account(doc, seal, [read(root/f'{name.lower()}-{i:02d}'/'report.json')
                               for i in range(len(doc['blocks']))])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path, help='directory containing the independently verified block folders')
    cli.add_argument('--index', type=Path, required=True)
    cli.add_argument('--seal', required=True, help='obtain independently, not from the submitted reports')
    cli.add_argument('--verify', type=Path, help='also require an exact match to a previously issued card')
    args = cli.parse_args()
    result = inspect(args.root, read(args.index), args.seal)
    if args.verify:
        require(pin(read(args.verify)) == pin(result), 'different accounting card')
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
