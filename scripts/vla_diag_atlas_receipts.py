"""Audit native Atlas dual-task receipts, using only the standard library.

No execution authority. The kit pin, policy identity, block length, job list and
receipt pins must come from the evaluator, never from the submitted receipts.
This checks evidence consistency, NOT the private physics replay or the model.
"""
from hashlib import sha256
import json
from math import isclose, isfinite
import re

N = 560
ATOMS = ('ap', 'ar', 'bp', 'br')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def load(raw):
    def unique(pairs):
        doc = dict(pairs)
        require(len(doc) == len(pairs), 'duplicate JSON field')
        return doc
    def invalid(value):
        raise ValueError('non-finite JSON number: ' + value)
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def pin(doc):
    return sha256(json.dumps(doc, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def digest(s):
    return type(s) is str and re.fullmatch('[0-9a-f]{64}', s) is not None


def kit_records(root, kit):
    """Read only the fixed members. Recompute both metadata and scene commitments."""
    def read(path, expected):
        require(path.is_file() and not path.is_symlink() and not path.parent.is_symlink(), 'missing or linked file')
        raw = path.read_bytes()
        require(sha256(raw).hexdigest() == expected, 'kit digest')
        return raw
    idx = load(read(root/'index.json', kit))
    require(idx['budget'] == N and idx['hz'] == 20 and idx['reset_ticks'] == 30, 'wrong protocol')
    read(root/'verify_native.py', idx['verifier'])
    records = {}
    for i, item in enumerate(idx['entries']):
        name = f'{i:04d}'
        require(item['path'] == name, 'wrong kit order')
        row = load(read(root/name/'request.json', item['record']))
        t, ref = row['task'], row['expected']
        rid = t['request_id']
        require(rid == item['request'] and rid not in records and t['seed'] == ref['seed']
                and t['bddl_sha256'] == ref['bddl'], 'wrong kit fields')
        read(root/name/'episode.bddl', ref['bddl'])
        records[rid] = row
    require(len(records) == idx['counts']['requests'] > 0, 'incomplete kit')
    return records


def trial_key(t, identity):
    require(set(identity) == {'policy', 'adapter', 'reset_seed'} and digest(identity['adapter'])
            and type(identity['policy']) is str and re.fullmatch('[a-f0-9]{40}([a-f0-9]{24})?', identity['policy'])
            and type(identity['reset_seed']) is int and 0 <= identity['reset_seed'] < 2**32, 'unfixed identity')
    return pin(dict(protocol='atlas-dual-lockstep-v1', bddl=t['bddl_sha256'], start=t['start_id'], seed=t['seed'],
                    condition='clean', prompt=t['instruction'], **identity, budget=N, control_hz=20))


def times(online, block, first):
    require(type(block) is int and 1 <= block <= N, 'invalid block length')
    steps = list(range(1, N+1, block))
    require(set(online) == {'clock', 'changed_frames', 'changed_queries', 'query_ticks', 'worker_ms_p50_p95'}
            and online['changed_frames'] == online['changed_queries'] == []
            and pin(online['query_ticks']) == pin(steps), 'changed query schedule')
    q = online['worker_ms_p50_p95']
    require(type(q) is list and len(q) == 2 and all(type(x) is float and isfinite(x) for x in q)
            and 0 < q[0] <= q[1], 'worker latency')
    clocks = online['clock']
    require(set(clocks) == {'full', 'first_strict'}, 'clock windows')
    full = clocks['full']
    for report, end in ((full, N), (clocks['first_strict'], first)):
        if end is None:
            require(report is None, 'time for unobserved event')
            continue
        require(type(end) is int and 10 <= end <= N and type(report) is dict and set(report) == set(
            'ticks wall_s sim_s blocked_s request_sum_s request_union_s nonblocking_inflight_s '
            'complete_calls inflight_calls p50_ms p95_ms sim_per_wall wall_minus_sim_s'.split())
            and all(type(v) in (int, float) and isfinite(v) for v in report.values())
            and all(type(report[k]) is int for k in ('ticks', 'complete_calls', 'inflight_calls')), 'clock schema')
        wall, sim, wait = (report[n] for n in ('wall_s', 'sim_s', 'blocked_s'))
        require(report['ticks'] == end and abs(sim-end/20) < 1e-7 and 0 < wait <= wall
                and wait == report['request_union_s'] == report['request_sum_s']
                and report['nonblocking_inflight_s'] == report['inflight_calls'] == 0
                and report['complete_calls'] == sum(t <= end for t in steps)
                and 0 < report['p50_ms'] <= report['p95_ms'] <= wait*1000 + 1e-6
                and isclose(wall-sim, report['wall_minus_sim_s'], abs_tol=1e-9)
                and isclose(sim/wall, report['sim_per_wall']) and wait <= full['blocked_s']
                and (wall < full['wall_s'] if end < N else pin(report) == pin(full)), 'inconsistent clock')
    return full


def events(record, physics):
    """Verify contact, local placement and quality semantics. Do not infer missing contact traces."""
    proc = physics['process']
    term = proc['terminal']
    streams = physics['dual']['atoms']
    require(proc['protocol'] == 'atlas-process-v1' and term['horizon'] == N and set(streams) == set(ATOMS)
            and all(type(x) is str and len(x) == N and re.fullmatch('[0-7]+', x) for x in streams.values())
            and digest(physics['dual']['prefix12']), 'atom evidence')
    values = {a:list(map(int, streams[a])) for a in ATOMS}
    for left, right in (('ap', 'ar'), ('bp', 'br')):
        require(all((a ^ b) & 4 == 0 for a,b in zip(values[left], values[right])), 'contact depends on destination')
    native = {k:all(x & 1 for x in v[-10:]) for k,v in values.items()}
    supported = {k:all(x & 3 == 3 for x in v[-10:]) for k,v in values.items()}
    window = [''.join(str(x & 3) for x in values[k][-10:]) for k in ATOMS]
    require(pin(physics['endpoint']) == pin(dict(predicates=native, supported=supported, window=window, language=None)),
            'terminal window')
    atoms = record['task']['goal'].split('-')
    require(atoms in (['ap', 'br'], ['ar', 'bp']), 'not a dual assignment')
    first_goal = next((i+1 for i in range(N) if all(values[a][i] & 1 for a in atoms)), None)
    goal = all(native[a] for a in atoms)
    names = [s+'_1' for s in record['objects']]
    targets, receivers, others = set(names[:2]), set(names[2:4]), set(names[4:])
    contact = term['terminal_contact_steps']
    require(set(contact) <= set(names) and all(type(t) is int and 1 <= t <= 10 for t in contact.values())
            and all(contact.get(name, 0) == sum(bool(x & 4) for x in values[k][-10:])
                    for k,name in zip(atoms, names[:2], strict=True)), 'terminal contacts')
    strict = goal and not contact
    released = targets.isdisjoint(contact)
    require(pin(first_goal) == pin(term['goal_first']) and term['goal_maintained'] is goal
            and term['strict'] is strict and term['relaxed'] is (goal and set(contact) <= receivers)
            and proc['targets_released'] is released, 'goal or release')
    first = term['strict_first']
    require(first is None or (type(first) is int and 10 <= first <= N and first_goal is not None
            and first >= first_goal+9 and all(x & 1 and not x & 4 for k in atoms for x in values[k][first-10:first])),
            'strict confirmation')
    followed = first is not None and first+20 <= N
    require((not strict or first is not None) and term['followed'] is followed
            and (type(term['strict20']) is bool if followed else term['strict20'] is None)
            and term['endpoint_strict_loss'] is (None if first is None else not strict), 'retention denominator')
    impact = proc['collateral']
    by = impact['by_body']
    n = impact['contact_ticks']
    require(set(by) == others and type(n) is int and 0 <= n <= N, 'bystanders')
    for r in by.values():
        require(type(r['contact_ticks']) is int and 0 <= r['contact_ticks'] <= n
                and all(type(r[k]) in (float,int) and isfinite(r[k]) and r[k] >= 0 for k in ('max_mm','max_deg'))
                and r['max_deg'] <= 180 and r['within_limits'] is (max(r['max_deg'], r['max_mm']) <= 10+1e-9),
                'bystander excursion')
    little = n <= 2 and all(r['within_limits'] for r in by.values())
    require(n <= sum(r['contact_ticks'] for r in by.values()) and impact['minimal_effect'] is little
            and type(term['other_steps']) is int and 0 <= term['other_steps'] <= n
            and type(term['other_run3']) is bool and (not term['other_run3'] or term['other_steps'] >= 3), 'contact count')
    grip, close = proc['stable_grips'], proc['close_segments']
    require(set(grip) == targets, 'missing target')
    for ticks in [close, *grip.values()]:
        require(type(ticks) is list and all(type(t) is int and 3 <= t <= N for t in ticks)
                and all(b-a >= 6 for a,b in zip(ticks,ticks[1:])), 'impossible segment')
    extra, retry = len(close) > 2, any(len(seq) > 1 for seq in grip.values())
    tolerant = goal and released and little
    brush = little and n > 0
    clean = tolerant and strict and not brush and len(close) == 2 and all(len(seq) == 1 for seq in grip.values())
    expected = dict(tolerant=tolerant, first_pass=clean, non_first_pass=tolerant and not clean,
                    with_extra_close=tolerant and extra, with_regrasp=tolerant and retry,
                    with_light_contact=tolerant and brush, other_non_first=tolerant and not (clean or extra or retry or brush))
    require(proc['extra_close'] is extra and proc['regrasp'] is retry and pin(proc['quality']) == pin(expected),
            'wrong tolerance or retry flags')
    return first


def check(record, receipt, ticket, block):
    require(set(receipt) == {'actual', 'ticket', 'transport', 'result'} and pin(ticket) == pin(receipt['ticket'])
            and pin(record['expected']) == pin(receipt['actual']), 'input or assignment')
    out, wire = receipt['result'], receipt['transport']
    p = out['physical']
    require(set(out) == {'condition', 'effect', 'key', 'goal', 'physical', 'online', 'replay'}
            and out['goal'] == record['task']['goal'] and out['condition'] == 'clean' and out['effect'] is None
            and out['key'] == ticket['key'] and p['actuation'] is None and p['pretrigger'] is None
            and out['replay'] == pin(p) and all(digest(p[k]) for k in ('commands_sha256', 'states_sha256', 'end')),
            'unbound replay')
    require(set(wire) == {'wire_views', 'packets', 'actions'} and wire['wire_views'] == record['expected']['rgb']
            and wire['actions'] == p['commands_sha256'] and type(wire['packets']) is list
            and len(wire['packets']) == len(range(1, N+1, block)) and all(map(digest, wire['packets'])), 'policy transport')
    return times(out['online'], block, events(record, p))
