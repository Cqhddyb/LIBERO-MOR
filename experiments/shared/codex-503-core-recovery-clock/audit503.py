"""Independent set arithmetic on the published arrays. No scorer, NumPy, SSH or simulation."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent
KEYS = ('s0', 'C3a_displacement', 'C3b_grasp_slip')


def check(ok, why):
    if not ok:
        raise ValueError(why)


def load(path, digest=None):
    buf = path.read_bytes().replace(b'\r\n', b'\n')
    check(not digest or sha256(buf).hexdigest() == digest, path.name)
    return json.loads(buf)


def population():
    core = load(S/'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
                '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')['episodes']
    scores = load(S/'codex-024-b3/ten_policy/ledger.json',
                  'b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f')
    firsts = load(S/'codex-030-benchmark-execution/core_firsts.json',
                  'b6b4188844a5d9bbab663e87510b3f5053bec2e80c8693a74ee1cf3619e2834e')
    proof = load(HERE/'physical.json', '54427a0d5fd0bf3756f0825b490da716a5826ed3ac603521583089138f1f9b1c')
    idx = {(e['task_uid'], e['init_index'], e['probe']): i for i, e in enumerate(core)}
    loc = {}
    for t, i, p in idx:
        if p == KEYS[-1]:
            group = tuple(idx[t, i, probe] for probe in KEYS)
            g, = {core[j]['pair_group_id'] for j in group}
            check(g not in loc and len({core[j]['seed'] for j in group}) == 1, 'group identity')
            loc[g] = group
    check(len(idx) == 560 and len(loc) == 40 and sorted(loc) == proof['groups'], 'schedule')
    check(scores['models'].keys() == firsts['models'].keys() == proof['models'].keys(), 'models')
    return core, loc, scores, firsts, proof


def summary(keys, sets):
    return {k: len(keys & v) for k, v in sets.items()}


def paired(a, b, base):
    def rate(sub):
        return dict(k=len(sub), n=len(base), rate=round(len(sub)/len(base), 6))
    return dict(n=len(base), both=len(a & b), before_only=len(a-b), after_only=len(b-a),
                neither=len(base-a-b), before=rate(a), after=rate(b), delta=(len(b)-len(a))/len(base))


def participant(mid, data):
    core, loc, scores, firsts, proof = data
    universe = set(loc)
    cols = firsts['models'][mid]['rows']
    bits = scores['models'][mid]['core']
    side = dict(zip(proof['groups'], proof['models'][mid], strict=True))
    check(all(q[0] is True for q in side.values()), 'handover')
    states = []
    for j in range(3):
        strict = {g for g, ids in loc.items() if bits[ids[j]] == '1'}
        evidence = {g: cols[ids[j]] for g, ids in loc.items()}
        lost = {g for g, r in evidence.items() if r[3] is not None} - strict
        kept = {g for g, r in evidence.items() if r[8] is True}
        other = {g for g, r in side.items() if r[5+j][1]}
        states.append(dict(n=universe, strict=strict, lost=lost,
                           followed={g for g, r in evidence.items() if r[8] is not None}, strict20=kept,
                           strict20_then_lost=kept & lost,
                           endpoint_contact={g for g, r in evidence.items() if r[6] and r[7]},
                           relaxed_only={g for g, r in side.items() if r[5+j][0]} - strict,
                           other_run3=other, strict_and_other_run3=strict & other))
    a, b, c = [x['strict'] for x in states]
    sl = {g: cols[ids[-1]][9:] for g, ids in loc.items()}
    applied = {g for g, x in side.items() if x[2] is not None}
    stable = {g for g, x in side.items() if x[3]}
    xy = {g: tuple(side[g][2]) for g in applied}
    fired = {g for g, r in sl.items() if r[0] is not None}
    drop, grip, lift = [{g for g, r in sl.items() if r[i]} for i in (1, 2, 3)]
    check(lift <= grip <= drop <= fired and grip == {g for g, x in side.items() if x[4] is not None}, 'chain')
    available = {g: core[loc[g][-1]]['max_steps'] - sl[g][0] - 15 for g in fired}
    base = dict(n=universe, clean=a, shift=b, slip=c, delivered=applied, confirmed=drop,
                three_strict=a & b & c, both_exposures=applied & drop, exposed_clean=applied & drop & a,
                exposed_three_strict=applied & drop & a & b & c)
    task = {g: core[ids[0]]['task_uid'] for g, ids in loc.items()}
    by_task = {t: summary({g for g in loc if task[g] == t}, base) for t in set(task.values())}
    breadth = [sum(r['exposed_three_strict'] >= k for r in by_task.values()) for k in range(1, 6)]
    shift = dict(applied=summary(applied, states[1]), not_applied=summary(universe-applied, states[1]),
                 vectors=[list(k)+[n] for k,n in sorted(Counter(xy.values()).items())],
                 stable_any=len(stable), stable_any_and_strict=len(stable & b))
    slip = {k: summary(s, states[2]) for k,s in dict(untriggered=universe-fired,
            unconfirmed_after_trigger=fired-drop, confirmed=drop, no_regrasp=drop-grip,
            regrasp_without_relift=grip-lift, relift=lift).items()}
    slip.update(triggered=len(fired), open_completed=sum(v >= 0 for v in available.values()), windows={})
    support = {}
    for w in (20, 60, 120):
        full = {g for g in drop if available[g] >= w}
        hit = {g for g in grip if side[g][4] <= w}
        slip['windows'][str(w)] = dict(confirmed=len(drop), hit=len(hit), observed_miss=len(full-hit),
                censored=len(drop-full-hit), full=len(full), hit_full=len(full & hit),
                before_or_at_release=sum(side[g][4] <= 0 for g in grip))
        lost = states[2]['lost']
        support[w] = full, dict(hit=hit, hit_and_strict=hit & c, hit_and_lost=hit & lost,
                                strict=c, lost=lost, relift=lift, regrasp=grip)
    expected = dict(overall=summary(universe, base), by_task=by_task, exposed_three_strict_tasks_at_least_1_to_5=breadth,
                    strict_clean_vs_shift=paired(a,b,universe), strict_clean_vs_slip=paired(a,c,universe),
                    assigned={k:summary(universe, v) for k,v in zip(('clean','shift','slip'),states,strict=True)},
                    shift=shift, slip=slip)
    return expected, support, base, xy, task


def verify(doc):
    data = population()
    _, loc, scores, firsts, proof = data
    people = {m: participant(m, data) for m in scores['models']}
    check(doc['source_cards'] == {m:r['card_sha256'] for m,r in scores['models'].items()} and
          doc['assigned'] == 40 and doc['main_window'] == 60 and doc['official'] is False and doc['new_runs'] == 0
          and doc['manifest'] == firsts['manifest_sha256'] and doc['ledger'] == firsts['ledger_sha256']
          and doc['events'] == proof['events'] and doc['supplement'] == sha256(
              (HERE/'physical.json').read_bytes().strip()).hexdigest(), 'identity')
    check(doc['models'] == {m:v[0] for m,v in people.items()}, 'individual counts')
    common = {g for g,x in zip(proof['groups'], proof['common_start'], strict=True) if x}
    def intersect(name):
        return common.intersection(*(v[2][name] for v in people.values()))
    shifts = intersect('delivered')
    same = {g for g in shifts if len({v[3][g] for v in people.values()}) == 1}
    check([doc[k] for k in ('common_start', 'common_shift', 'same_shift', 'common_drop')] ==
          [sorted(s) for s in [common, shifts, same, intersect('confirmed')]], 'shared opportunities')
    task = next(iter(people.values()))[4]
    windows = {}
    for w in (20, 60, 120):
        def tally(keys):
            return dict(n=len(keys), models={m:summary(keys,v[1][w][1]) if keys else None for m,v in people.items()})
        available = common.intersection(*(r[1][w][0] for r in people.values()))
        windows[str(w)] = block = {}
        for label, keys in [('all',available), ('all_clean', available & intersect('clean'))]:
            block[label] = dict(groups=sorted(keys), **tally(keys))
            if w == 60:
                tasks = {t:{g for g in loc if task[g] == t} for t in set(task.values())}
                block[label]['by_task'] = {t:tally(keys & sub) for t,sub in tasks.items()}
                block[label]['omit_task'] = {t:tally(keys-sub) for t,sub in tasks.items()}
    check(windows == doc['common_windows'], 'common window or omitted source task')


if __name__ == '__main__':
    verify(load(HERE/'report.json'))
    print('Verified 10 x 40 triples, individual outcomes, 3 deadlines, shared and clean supports, leave-one-task-out.')
