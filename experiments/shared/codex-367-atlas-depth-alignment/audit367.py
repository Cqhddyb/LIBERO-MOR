"""Recount v1 from compact evaluator signals. Python 3.10+, no simulator."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan367 import ARMS, HERE, PHASES, VIEWS, encode, group, locked, need, pin, read, save, task, valid

IDLE = sha256(struct.pack('<7f', 0, 0, 0, 0, 0, 0, -1)*task.TICKS).hexdigest()


def screen(pair):
    need(type(pair) is list and len(pair) == 2, 'two initializations required')
    for entry in pair:
        need(set(entry) == {'start', 'rgb', 'pixels', 'mask'}, 'screen fields')
        s = entry['start']
        need(set(s) == {'surface', 'contact', 'initial_zone', 'shift_um', 'angle_mdeg', 'reset', 'end',
                        'gap_um', 'side_um'} and valid(s['reset']) and valid(s['end']), 'reset fields')
        need(all(type(s[k]) is bool for k in ('surface', 'contact', 'initial_zone')) and
             all(type(s[k]) is int and 0 <= s[k] <= 10000000 for k in ('shift_um', 'angle_mdeg', 'side_um'))
             and type(s['gap_um']) is int and abs(s['gap_um']) <= 10000000, 'reset data')
        need(set(entry['rgb']) == set(VIEWS) and len(set(entry['rgb'].values())) == 2 and
             all(valid(v) for v in entry['rgb'].values()) and valid(entry['mask']) and
             type(entry['pixels']) is list and len(entry['pixels']) == 3 and
             all(type(n) is int and n >= 0 for n in entry['pixels']) and sum(entry['pixels']) <= 256**2,
             'invalid views')
    # Do not pool a mismatched pair or continue after nondeterministic evidence.
    need(encode(pair[0]) == encode(pair[1]), 'role-dependent reset, history or image')
    return [name for name, ok in (
        ('support', s['surface']), ('contact', not s['contact']), ('nominal', not s['initial_zone']),
        ('shift', s['shift_um'] <= 5000), ('rotation', s['angle_mdeg'] <= 5000),
        ('gap', 70000 <= abs(s['gap_um']) <= 130000), ('lateral', s['side_um'] >= 190000),
        ('visibility', min(pair[0]['pixels'][:2]) >= 12)) if not ok]


def recount_arm(record, key, start, arm):
    need(set(record) == {'key', 'motion', 'wall_ns', 'replay_ns', 'replayed'} and record['key'] == key and
         all(type(record[k]) is int and 0 < record[k] < task.WALL_NS for k in ('wall_ns', 'replay_ns')),
         'unexpected control, key or wall time')
    m = record['motion']
    need(set(m) == {'start', 'states', 'commands', 'raw', 'signals', 'sim_us', 'key'} and m['key'] == key
         and m['start'] == pin(start) and type(m['sim_us']) is int and m['sim_us'] == 14000000 and
         all(valid(m[k]) for k in ('commands', 'states', 'raw')) and record['replayed'] == pin(m),
         'missing independent replay or changed motion')
    need((m['commands'] == IDLE) == (arm == 'idle'), 'incorrect neutral action commitment')
    a, b = [task.score(m['signals'], start['gap_um'], role) for role in (0, 1)]
    need(a['relation20'] == b['relation20'], 'relation changed with roles')
    if arm == 'idle':
        need(not a['relation20'] and a['first_touch'] is None and not a['low_impact'] and not b['low_impact'],
             'idle control failed')
    return [a, b]


def recount_group(doc, index, plan):
    job = group(index)
    need(set(doc) == {'index', 'plan', 'screens', 'arms'} and type(doc['index']) is int and
         index == doc['index'] and doc['plan'] == plan, 'wrong design')
    excluded = screen(doc['screens'])
    need(type(doc['arms']) is list and len(doc['arms']) == (0 if excluded else 3), 'incomplete control panel')
    results = []
    if not excluded:
        for record, key, arm in zip(doc['arms'], job['keys'], ARMS, strict=True):
            results.append(recount_arm(record, key, doc['screens'][0]['start'], arm))
    own = [results[j][j]['strict'] for j in (0, 1)] if results else []
    crossed = [results[j][1-j]['strict'] for j in (0, 1)] if results else []
    status = ('rejected' if excluded else 'ambiguous' if any(crossed) else
              'paired' if all(own) else 'one-sided' if any(own) else 'neither')
    return dict(index=index, graph=job['graph'], exclusions=excluded, status=status, scores=results)


def counts(rows):
    status = Counter(r['status'] for r in rows)
    active = [r['scores'] for r in rows if r['scores']]
    own = [pair[j][j] for pair in active for j in (0, 1)]
    wrong = [pair[j][1-j] for pair in active for j in (0, 1)]
    names = ('relation20', 'released20', 'nominal20', 'strict', 'low_impact', 'ever_lost', 'lost_at_end',
             'other_first', 'bilateral_ticks')
    def tally(items):
        return {k:sum(bool(a[k]) for a in items) for k in names}
    return dict(designs=len(rows), screen_pass=len(active), controls=3*len(active), replays=3*len(active),
                pushes=len(own), idle=len(active), own=tally(own), swapped=tally(wrong),
                wrong_role_accepted_by_relation_only=sum(a['relation20'] and not a['strict'] for a in wrong),
                own_strict_with_wrong_role_relation=sum(a['strict'] and b['relation20'] and not b['strict']
                                                        for a,b in zip(own, wrong, strict=True)),
                exclusions=dict(Counter(x for r in rows for x in r['exclusions'])), status=dict(status))


def report(docs, indices, plan):
    need(type(docs) is list and len(docs) == len(indices), 'partial ledger')
    rows = [recount_group(d, i, plan) for i,d in zip(indices, docs, strict=True)]
    approved = [r for r in rows if r['status'] == 'paired']
    requests = [task.generate(r['index'], j)[0] for r in approved for j in (0, 1)]
    rooms = sorted({r['graph'].split('--')[0] for r in rows})
    summary = dict(plan=plan, ledger=pin(docs), scores=pin(rows), totals=counts(rows),
                   surfaces={room:counts([r for r in rows if r['graph'].startswith(room+'--')]) for room in rooms},
                   paired_ids=[r['index'] for r in approved], qualified_graphs=len({r['graph'] for r in approved}),
                   qualified_requests=len(requests), ordered_meanings=len({tuple(j['semantic']) for j in requests}),
                   policy_runs=0)
    return summary, rows


def verify(phase, plan):
    docs = read(HERE/(phase+'.json.gz'))
    summary, _ = report(docs, PHASES[phase], plan)
    need(encode(summary) == encode(read(HERE/(phase+'.summary.json'))), 'changed published evidence')
    return docs, summary


def publish(work, phase, plan):
    docs = [read(work/str(i)/'verified.json') for i in PHASES[phase]]
    summary, _ = report(docs, PHASES[phase], plan)
    need(encode(summary) == encode(read(work/'complete.json')), 'unsealed panel')
    with (HERE/(phase+'.json.gz')).open('xb') as f:
        f.write(gzip.compress(encode(docs)+b'\n', mtime=0))
    save(HERE/(phase+'.summary.json'), summary)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase', choices=('pilot', 'rest', 'all'))
    cli.add_argument('--publish', type=Path, help='completed, private phase folder only')
    cli.add_argument('--index', type=int, help='print both readings of every control on a single design')
    args = cli.parse_args()
    plan = locked()
    if args.publish:
        need(args.phase in PHASES, 'publish each phase separately')
        publish(args.publish, args.phase, plan)
    phases = list(PHASES) if args.phase == 'all' else [args.phase]
    inputs = [d for p in phases for d in verify(p, plan)[0]]
    summary, rows = report(inputs, [i for p in phases for i in PHASES[p]], plan)
    if args.index is not None:
        summary, = [r for r in rows if r['index'] == args.index]
    import json
    print(json.dumps(summary, indent=2, sort_keys=True))
