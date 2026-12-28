"""Audit native coverage of Atlas Joint, distinct from controller feasibility.

Python 3.10+, no dependencies. The inventory reflects one published snapshot.
It is not a scheduler, a source of permission to run missing trials or a live queue.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

if __package__:
    from . import vla_diag_atlas_catalog as catalog
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vla_diag_atlas_catalog as catalog

HERE = catalog.ROOT.parent / 'codex-233-atlas-native-joint-coverage'
PIN = '85f87c1b2bebc5af9d393df345acb205d40f0e56f810cf5c11e4259a19d27821'
POLICIES = ('tbd', 'molmo')
SIZES = dict(first=178, next=152, low=80, shared=74)
LAYER = dict(first='original', next='original', low='low', shared='shared')
METRICS = ('strict','tolerant','first_pass','any_ever','any_final','lost_all')
STATUS = ('complete_panel','partial_panel_receipt','reserved_222','camera_excluded','no_registration')
need = catalog.require


def digest(doc):
    return catalog.base.sha(catalog.base.canonical(doc))


def source():
    raw = gzip.decompress((HERE / 'native.json.gz').read_bytes())
    need(sha256(raw).hexdigest() == PIN, 'unbound policy evidence')
    data = json.loads(raw)
    need(data['schema'] == 'joint-native-sources-v1' and set(data['panels']) == set(POLICIES)
         and data['snapshot'] == 'f844d46', 'wrong snapshot')
    return data


def trial_key(task, identity):
    return digest(dict(protocol='atlas-dual-lockstep-v1', bddl=task['bddl_sha256'], start=task['start_id'],
                       seed=task['seed'], condition='clean', prompt=task['instruction'],
                       **identity, budget=560, control_hz=20))


def select(data, part):
    need(part in ('pilot','full'), 'unknown split')
    by_policy = {}
    for policy in POLICIES:
        entries = {}
        for group, n in SIZES.items():
            rows = data['panels'][policy][group]['rows']
            need(len(rows) == n, 'unexpected source size')
            if part == 'pilot':
                if group == 'shared':
                    rows = [r for r in rows if r['index'] in (0,17)]
                else:
                    rows = [r for r in rows if r['start'] == rows[0]['start']]
                need(len(rows) == 2, 'not the registered pilot')
            for r in rows:
                need(r['request'] not in entries, 'duplicate native request')
                entries[r['request']] = group, r
        by_policy[policy] = entries
    need(by_policy['tbd'].keys() == by_policy['molmo'].keys(), 'unmatched rosters')
    return by_policy


def verified_events(r):
    first, last = r['first'], r['last']
    need(len(first) == len(last) == 2 and all(x is None or (type(x) is int and 10<=x<=560) for x in first)
         and all(type(v) is bool and (not v or t is not None) and (t != 560 or v)
                 for t,v in zip(first,last,strict=True)), 'impossible local placement history')
    row = {k:r[k] for k in METRICS[:3]}
    need(all(type(v) is bool for v in row.values()) and
         (not row['first_pass'] or (row['tolerant'] and row['strict'])), 'wrong endpoint evidence')
    return dict(row, any_ever=any(first), any_final=any(last), lost_all=any(first) and not any(last))


def metadata(entry):
    task = entry['task']
    return dict(layer=entry['layer'], request=task['request_id'], start=task['start_id'],
                workspace=task['arena'], scene=task['scene_id'], semantic=task['semantic_id'],
                bddl=task['bddl_sha256'], seed=task['seed'])


def parity(entry, r):
    proof = entry['evidence']
    need(all(re.fullmatch('[a-f0-9]{64}', r[k]) for k in ('trace','end')), 'invalid state commitment')
    return dict(trace=proof['trace'] == r['trace'], end=proof['end'] == r['end'])


def bind(entry, group, r, profile, *, native_only=False):
    task = entry['task']
    fields = metadata(entry)
    need(LAYER[group] == entry['layer'] and all(r[k] == fields[k] for k in ('start','seed','bddl','request','semantic')),
         'different task')
    # Keep the original exact check by default. An explicitly requested native-only
    # comparison must still verify both native histories against each other.
    match = parity(entry, r)
    need(all(match.values()) or (native_only and entry['layer']=='original'), 'different reset or handover')
    need(r['profile'] == profile['profile'] and r['key'] == trial_key(task,profile['identity']),
         'wrong checkpoint, profile or policy key')
    need(set(r['rgb']) == {'agentview','robot0_eye_in_hand'} and len(set(r['rgb'].values())) == 2 and
         all(re.fullmatch('[a-f0-9]{64}',x) for x in r['rgb'].values()), 'missing camera pair')
    receipt = r['receipt'] if group == 'shared' else r
    if receipt is not None:
        need(all(re.fullmatch('[a-f0-9]{64}',receipt[k]) for k in ('raw','replay')), 'missing physical evidence')
    status = ('complete_panel' if group != 'shared' else
              'partial_panel_receipt' if receipt is not None else 'reserved_222')
    return dict(status=status, raw=receipt and receipt['raw'], replay=receipt and receipt['replay'],
                events=verified_events(r) if group != 'shared' else None)


def join(data, cases, part, *, native_only=False):
    lookup = select(data, part)
    expected = lookup['tbd'].keys()
    excluded = set(data['camera_excluded'])
    seen, matched, keys, views = set(), set(), set(), {}
    ledger = []
    for entry, _ in cases:
        doc = metadata(entry)
        request, start = doc['request'], doc['start']
        if part == 'pilot' and request not in expected:
            continue
        need(request not in seen, 'repeated catalog request')
        seen.add(request)
        doc.update(group=None, results={}, witness_match=None, native_input=None)
        if request in expected:
            need(start not in excluded, 'camera exclusion was scored')
            matched.add(request)
            doc['group'] = lookup['tbd'][request][0]
            for policy in POLICIES:
                group, r = lookup[policy][request]
                need(group == doc['group'] and r['key'] not in keys, 'mixed source or duplicate key')
                keys.add(r['key'])
                state = {k:r[k] for k in ('trace','end','rgb')}
                need(views.setdefault(start,state) == state, 'different native observation or reset at same start')
                doc['results'][policy] = bind(entry,group,r,data['profiles'][policy], native_only=native_only)
                doc.update(witness_match=parity(entry,r), native_input=digest(state))
        else:
            need(doc['layer'] != 'shared' and (start in excluded) == (doc['layer']=='original'),
                 'missing registration or unaccounted exclusion')
            status = 'camera_excluded' if start in excluded else 'no_registration'
            for policy in POLICIES:
                doc['results'][policy] = dict(status=status,raw=None,replay=None,events=None)
        ledger.append(doc)
    need(matched == expected and len(keys) == 2*len(expected), 'orphaned model evidence')
    if part == 'full':
        need(len(seen) == sum(catalog.SIZES.values()) and
             {r['start'] for r in ledger if r['results']['tbd']['status']=='camera_excluded'} == excluded,
             'catalog or camera partitions changed')
    return ledger


def units(rows):
    return dict(requests=len(rows),starts=len({r['start'] for r in rows}),
                graphs=len({r['scene'] for r in rows}),semantics=len({r['semantic'] for r in rows}),
                workspaces=len({r['workspace'] for r in rows}))


def coverage(rows):
    sets = {p:{r['request'] for r in rows if r['results'][p]['raw'] is not None} for p in POLICIES}
    both, either = sets['tbd'] & sets['molmo'], sets['tbd'] | sets['molmo']
    scope = {k:units([r for r in rows if r['request'] in ids]) for k,ids in
             dict(**sets,both=both,either=either,neither={r['request'] for r in rows}-either).items()}
    states = {p:Counter(r['results'][p]['status'] for r in rows) for p in POLICIES}
    need(all(set(c) <= set(STATUS) for c in states.values()), 'unknown status')
    matched = {r['request'] for r in rows if r['witness_match'] and all(r['witness_match'].values())}
    exact = {k:units([r for r in rows if r['request'] in ids & matched])
             for k,ids in dict(**sets, both=both, either=either).items()}
    states_seen = Counter(''.join('1' if r['witness_match'][k] else '0' for k in ('trace','end'))
                          for r in rows if r['request'] in either)
    return dict(total=units(rows), verified=scope, model_requests=sum(map(len,sets.values())),
                exact_witness_reset=exact, trace_end_on_verified={k:states_seen[k] for k in ('00','01','10','11')},
                status={p:{k:states[p][k] for k in STATUS} for p in POLICIES})


def breadth(observations):
    """One bool per (goal conjunction, workspace). No imputation of untested settings."""
    groups = defaultdict(dict)
    for semantic, workspace, passed in observations:
        need(type(passed) is bool and semantic and workspace and workspace not in groups[semantic],
             'expected one verified result per semantic/workspace')
        groups[semantic][workspace] = passed
    need(groups, 'no observations')
    repeat = [v for v in groups.values() if len(v) >= 2]
    rates = [Fraction(sum(v.values()),len(v)) for v in groups.values()]
    mean = sum(rates) / len(groups)
    return dict(yes=sum(sum(v.values()) for v in groups.values()), n=sum(map(len,groups.values())),
                unique=len(groups), at_least_once=sum(bool(v) for v in rates),
                semantic_mean=dict(numerator=mean.numerator, denominator=mean.denominator),
                repeated=dict(n=len(repeat), never=sum(not any(v.values()) for v in repeat),
                    some=sum(any(v.values()) and not all(v.values()) for v in repeat),
                    all=sum(all(v.values()) for v in repeat)))


def comparison(rows):
    need(rows and all(r['results'][p]['status'] == 'complete_panel' for r in rows for p in POLICIES),
         'cannot score a partial panel')
    groups = defaultdict(set)
    for r in rows:
        groups[r['start']].add(r['request'])
    need(all(len(g) == 2 for g in groups.values()), 'missing reversed assignment')
    stats = {}
    for m in METRICS:
        def bit(r, p):
            return r['results'][p]['events'][m]
        by_policy = {p:breadth((r['semantic'], r['workspace'], bit(r,p)) for r in rows) for p in POLICIES}
        by_policy['both'] = sum(all(bit(r,p) for p in POLICIES) for r in rows)
        by_policy['neither'] = sum(not any(bit(r,p) for p in POLICIES) for r in rows)
        stats[m] = by_policy
    for p in POLICIES:
        need(stats['any_final'][p]['yes'] + stats['lost_all'][p]['yes'] == stats['any_ever'][p]['yes'],
             'placement transitions inconsistent')
    return dict(population=units(rows), metrics=stats)


def report(part):
    data = source()
    card, cases = catalog.catalog()
    rows = join(data,cases,part,native_only=True)
    closed = [r for r in rows if r['group'] in ('first','next','low')]
    exact = all(all(r['witness_match'].values()) for r in closed)
    doc = dict(schema='atlas-joint-native-coverage-v1', snapshot=data['snapshot'], scope=part,
               sources=PIN, catalog=card['records'], ledger=digest(rows), coverage=coverage(rows),
               by_layer={k:coverage([r for r in rows if r['layer']==k]) for k in catalog.LAYERS},
               by_workspace={w:coverage([r for r in rows if r['workspace']==w])
                             for w in sorted({x['workspace'] for x in rows})},
               native_only=comparison(closed), exact_witness_score=comparison(closed) if exact else None,
               exact_gate_passed=exact, whole_catalog_score=None, shared_score=None,
               new_physical_trials=0, new_policy_calls=0)
    return doc, rows


def published(part):
    doc, rows = report(part)
    need(catalog.canonical(doc) == (HERE / (part+'.json')).read_bytes().replace(b'\r\n',b'\n'), 'card drift')
    return doc, rows


def export(folder, part):
    doc, rows = published(part)
    folder.mkdir(parents=True)
    for name, obj in [('summary',doc), ('requests',rows)]:
        with (folder / (name+'.json')).open('xb') as stream:
            stream.write(catalog.canonical(obj))
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--part',choices=('pilot','full'),default='full')
    parser.add_argument('--require-witness-parity',action='store_true',
                        help='refuse if any registered start differs from its original witness')
    parser.add_argument('--out',type=Path,help='write an evaluator-only snapshot in a new directory')
    args = parser.parse_args()
    if args.require_witness_parity:
        join(source(),catalog.catalog()[1],args.part)
    doc = export(args.out,args.part) if args.out else published(args.part)[0]
    print(json.dumps(doc,indent=2,sort_keys=True))
