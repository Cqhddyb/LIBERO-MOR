"""Standard-library cross-check. No scorer imports; count sets directly from frozen arrays."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
ORIGINAL = S/'codex-030-benchmark-execution'
KEYS = ('none', 'requested_set', 'other_or_multiple')
NAMES = ('no_target_touch', 'touch_no_grasp', 'grasp_no_goal', 'goal_no_strict_streak', 'strict_then_lost')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, digest=None):
    buf = path.read_bytes().replace(b'\r\n', b'\n')
    if digest:
        check(sha256(buf).hexdigest() == digest, path.name)
    return json.loads(buf)


def raw_inputs():
    eps = read(S/'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
               '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')['episodes']
    ledger = read(S/'codex-024-b3/ten_policy/ledger.json',
                  'b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f')
    first = read(ORIGINAL/'core_firsts.json', 'b6b4188844a5d9bbab663e87510b3f5053bec2e80c8693a74ee1cf3619e2834e')
    pairs = read(HERE/'paired.json', '8913b30a8468087962c03ad9717ae97bb727ad6e802d44b0a5e17fb2078c9442')
    ext = read(ORIGINAL/'external_core.json', '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af')
    return eps, ledger['models'], first['models'], pairs, ext


def population(eps):
    # Use indices by task and slot rather than a join by sorted pair keys.
    tasks, strata, families = defaultdict(set), defaultdict(set), defaultdict(set)
    lookup = {(e['task_uid'], e['init_index'], e['probe']): i for i,e in enumerate(eps)}
    idx = {}
    for j, y in enumerate(eps):
        if y['probe'] != 'C2_rebind':
            continue
        task = y['task_uid']
        i = lookup[task, y['init_index'], 's0']
        check(eps[i]['pair_group_id'] == y['pair_group_id'] and eps[i]['seed'] == y['seed'], 'pair')
        if task.startswith('goal_'):
            stratum = 'object_and_destination' if task.startswith('goal_07_') else 'destination'
        else:
            stratum = {'spatial': 'referent', 'object': 'object', 'l10':
                       'two_mug_assignment' if task.startswith('l10_07_') else 'mug_then_close'}[task.split('_')[0]]
        tasks[task].add(j)
        strata[stratum].add(j)
        families[y['suite']].add(task)
        idx[j] = i
    check(len(lookup) == 560 and len(idx) == 80 and len(tasks) == 16 and len(strata) == 6, 'manifest')
    return tasks, strata, families, idx


def percentile(task_totals, families):
    # Explicit ordered draws within each family, then combine four histograms.
    hist = []
    for family in families.values():
        values = [task_totals[t] for t in family]
        hist.append(Counter(map(sum, product(values, repeat=len(values)))))
    weights = Counter()
    for (a,x), (b,y), (c,z), (d,w) in product(*(h.items() for h in hist)):
        weights[a+b+c+d] += x*y*z*w
    n = sum(weights.values())
    check(n == 5**10 * 4**4 * 2**2, 'bootstrap mass')
    def rank(k):
        for val, mass in sorted(weights.items()):
            k -= mass
            if k <= 0:
                return val
        raise ValueError('bad quantile')
    return [rank(n//40), rank(n*39//40)]


def external_rows(eps, ext):
    # Unpack only the raw fields used below, in the fixed v2 positions.
    bits, events, extra = {}, {}, {}
    for row in ext['rows']:
        i = row[0]
        if eps[i]['probe'] not in ('s0', 'C2_rebind'):
            continue
        bits[i] = str(int(row[1]))
        label, inst, step = row[11:14]
        code = 0 if step is None else 1 if label != 'other' and inst in eps[i]['primary_targets'] else 2
        events[i] = [*row[4:8], step, code, row[8], bool(row[9]), row[10]]
        extra[i] = [row[2], row[3], None, None]
    old = {r[0]: r[14] for r in ext['rows'] if eps[r[0]]['probe'] == 'C2_rebind'}
    starts = ext['handover_by_index']
    return bits, events, {j: [starts[i] == starts[j], None, None, old[j], extra[i], extra[j]]
                          for j,i in population(eps)[3].items()}


def verify_model(result, eps, bits, events, extras):
    tasks, strata, families, idx = population(eps)
    slots = set(idx)
    A = {j for j,i in idx.items() if bits[i] == '1'}
    B = {j for j in slots if bits[j] == '1'}
    nc = extras is None
    check((result['status'] == 'NC') == nc == all(bits[j] == '-' for j in slots), 'NC')
    check(result['n'] == 80 and result['original_strict'] == len(A) and result['by_task'].keys() == tasks.keys(), 'A')
    for key, outcomes in [('original', A), ('changed', B), ('both', A & B), ('delta', B)]:
        totals = {t: len(ids & outcomes) - (len(ids & A) if key == 'delta' else 0) for t,ids in tasks.items()}
        skip = nc and key != 'original'
        check(all(result['by_task'][t][key] == (None if skip else v) for t,v in totals.items()), 'task '+key)
        check(result['ci95_counts'][key] == (None if skip else percentile(totals, families)), 'interval '+key)
    if nc:
        check(all(result[k] is None for k in ('both_at_least_1_to_5', 'disjoint_tasks', 'overall', 'strata', 'single_switch')),
              'filled NC')
        return
    check(extras.keys() == slots and all(extras[j][0] is True for j in slots), 'handover')
    check(result['both_at_least_1_to_5'] == [sum(len(ids & A & B) >= n for ids in tasks.values()) for n in range(1,6)]
          and result['disjoint_tasks'] == sorted(t for t,s in tasks.items() if s & A and s & B and not s & A & B),
          'coverage')
    old = {j for j in slots if extras[j][3]}
    ever_a = {j for j,i in idx.items() if events[i][3] is not None}
    ever_b = {j for j in slots if events[j][3] is not None}
    def phase(j):
        return NAMES[max([0] + [k+1 for k,n in enumerate(events[j][:4]) if n is not None])]
    for key, group in [('all', slots), *strata.items()]:
        r = result['overall'] if key == 'all' else result['strata'][key]
        check(r['n'] == len(group), 'group size')
        for field, x, y in [('strict', A, B), ('ever', ever_a, ever_b), ('goals_on_b', old, B)]:
            check(r[field] == dict(both=len(group & x & y), a_only=len(group & x - y),
                                   b_only=len(group & y - x), neither=len(group - x - y)), field)
        loss = group & (A-B)
        check(r['a_only_b_phase'] == {name:sum(phase(j) == name for j in loss) for name in NAMES}, 'phase')
        check(r['a_only_flags'] == dict(old_on_b=len(loss & old), strict20_then_lost=sum(events[j][8] is True for j in loss),
                                        endpoint_contact=sum(events[j][6] and events[j][7] for j in loss)), 'flags')
        joint, loose = group & A & B, set(group)
        for name, col, strict, ever in [('original',4,A,ever_a), ('changed',5,B,ever_b)]:
            side = {j: events[idx[j] if col == 4 else j] for j in group}
            relaxed = {j for j in group if extras[j][col][0]}
            other = {j for j in group if extras[j][col][1]}
            held = {j for j,e in side.items() if e[8] is True}
            joint -= other
            loose &= relaxed
            def total(k):
                values = [extras[j][col][k] for j in group]
                return None if all(x is None for x in values) else sum(values)
            check(r[name] == dict(strict=len(group & strict), lost=len(group & ever - strict),
                                  strict20=len(held), strict20_then_lost=len(held-strict),
                                  followed=sum(e[8] is not None for e in side.values()),
                                  endpoint_contact=sum(e[6] and e[7] for e in side.values()),
                                  relaxed=len(relaxed), other_run3=len(other), strict_and_other=len(strict & other),
                                  relaxed_and_other=len(relaxed & other), replans=total(2), infer_us=total(3)), name)
        check((r['both_relaxed'], r['both_strict_no_run3']) == (len(loose), len(joint)), 'risk intersection')
        for n, field in enumerate(('same_actions', 'same_end'), 1):
            values = [extras[j][n] for j in group]
            check(r[field] == (None if all(x is None for x in values) else sum(values)), field)
    switch = strata['referent'] | strata['object']
    x = {k:{j for j in switch if events[idx[j]][5] == i} for i,k in enumerate(KEYS)}
    y = {k:{j for j in switch if events[j][5] == i} for i,k in enumerate(KEYS)}
    check(result['single_switch'] == dict(n=50, table={k:{h:len(x[k]&y[h]) for h in KEYS} for k in KEYS},
          both_strict=len(switch & A & B), both_requested_and_strict=len(x[KEYS[1]] & y[KEYS[1]] & A & B)), 'first')


def audit(report):
    eps, ledger, first, pairs, ext = raw_inputs()
    check(ledger.keys() == report['native'].keys() == pairs['models'].keys() and len(ledger) == 10, 'cohort')
    idx = population(eps)[3]
    for mid, rec in ledger.items():
        result = report['native'][mid]
        check(rec['card_sha256'] == result['card_sha256'], 'native card')
        raw = pairs['models'][mid]
        extra = None if raw is None else {j:raw[pairs['groups'].index(eps[j]['pair_group_id'])] for j in idx}
        verify_model(result, eps, rec['core'], first[mid]['rows'], extra)
    check(report['external_03']['card_sha256'] == ext['card_sha256'], 'external card')
    verify_model(report['external_03'], eps, *external_rows(eps, ext))


if __name__ == '__main__':
    audit(read(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'report.json'))
    print('OK: 720 native pairs, 80 NC baselines, separate external 80; 7 panels per consumer, 41 exact intervals')
