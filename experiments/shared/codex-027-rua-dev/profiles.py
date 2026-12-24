"""Descriptive, post-hoc profiles. Read frozen scores only; no simulator or new attempts."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-024-b3'))
import audit_expansion as audit
from audit_expansion import dc, require

ARCHIVE = audit.HERE / 'ten_policy'
LEDGER = 'b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f'
CELLS = dict(orig_A='s0', orig_B='C2_rebind', swap_A='C1_spatial', swap_B='C1C2_swapped_B')


def coverage(clean):
    by_task = defaultdict(dict)
    for (task, init), success in clean.items():
        require(success in (0, 1), 'Nonbinary clean score')
        by_task[task][init] = success
    require(len(by_task) == 20 and all(set(v) == set(range(5)) for v in by_task.values()), 'Clean grid')
    counts = {t: sum(y.values()) for t, y in by_task.items()}
    hist = Counter(counts.values())
    thresholds = [sum(k >= minimum for k in counts.values()) for minimum in range(1, 6)]
    require(sum(thresholds) == sum(clean.values()), 'Coverage integral')
    return dict(strict=sum(clean.values()), n=len(clean), per_task_out_of_5=counts,
                tasks_with_exactly_0_to_5=[hist[i] for i in range(6)], tasks_at_least_1_to_5=thresholds)


def paired(control, intervention):
    require(intervention and intervention.keys() <= control.keys(), 'Unmatched intervention')
    cells = Counter((control[key], v) for key, v in intervention.items())
    return dict(n=len(intervention), both=cells[1, 1], lost=cells[1, 0],
                gained=cells[0, 1], neither=cells[0, 0])


def quartets(sig, probes):
    if sig['status'] == 'NC':
        require('C2_rebind' not in probes and 'C1C2_swapped_B' not in probes, 'NC but language scores')
        return {'status': 'NC'}
    seen = set()
    expected = set(probes['C1C2_swapped_B'])
    counts, selected = Counter(), Counter()
    for q in sig['quartets']:
        key = q['task_uid'], q['init_index']
        require(key not in seen and key in expected, 'Duplicate or unexpected quartet')
        seen.add(key)
        strict = {name: bool(probes[probe][key]) for name, probe in CELLS.items()}
        require(strict == q['strict_outcomes'] and set(q['cells']) == set(CELLS), 'Quartet alignment')
        label = dc.classify_quartet_signature(q['cells'])
        require(label == q['signature'], 'Quartet signature')
        counts[label] += 1
        if strict['orig_A'] and strict['orig_B']:
            selected[label] += 1
    require(seen == expected and len(seen) == 25 and counts == sig['counts'], 'Quartet denominator')
    return dict(n=len(seen), all_signatures=dict(counts), original_both_strict_n=sum(selected.values()),
                original_both_strict_signatures=dict(selected))


def slip(card, bits):
    d = card['failure_stage_attribution']['dynamic_slip_recovery_c3b']
    n, triggered, drop = d['n_total'], d['triggered']['k'], d['confirmed_drop']['k']
    regrasp, relift, finish = (d[k + '_given_confirmed_drop'] for k in ('regrasp', 'relift', 'strict_complete'))
    require(40 == n == len(bits) and n >= triggered >= drop >= regrasp['k'] >= relift['k'] >= 0,
            'Event opportunity counts')
    require(all(v['n_confirmed'] == drop for v in (regrasp, relift, finish)) and
            sum(bits.values()) == d['strict_complete_all_denominator']['k'] and
            max(0, sum(bits.values()) + drop - n) <= finish['k'] <= min(drop, sum(bits.values())), 'Drop outcomes')
    return dict(n=n, triggered=triggered, confirmed=drop, regrasp_after_drop=regrasp['k'],
                relift_after_drop=relift['k'], strict_among_confirmed=finish['k'], strict_all=sum(bits.values()))


def build():
    require(audit.sha(ARCHIVE / 'ledger.json') == LEDGER, 'Unexpected ledger')
    ledger = audit.read(ARCHIVE / 'ledger.json')
    core, pace = audit.specs()
    require(ledger['manifest_sha256'] == audit.MANIFEST_HASH and
            set(ledger['models']) == set(audit.BASE) | set(audit.SHARDS), 'Archive identity')
    result = {}
    for mid, record in ledger['models'].items():
        card = (audit.frozen_card(mid) if mid in audit.BASE else
                audit.read(ARCHIVE / f'diagnostic_card_{mid}.json'))
        rows, _ = audit.decode(mid, card, record, core, pace)
        scores = defaultdict(dict)
        for row in rows:
            key = row['task_uid'], row['init_index']
            require(key not in scores[row['probe']], 'Repeated task/init')
            scores[row['probe']][key] = row['score']['strict']
        require(scores['C3a_displacement'].keys() == scores['C3b_grasp_slip'].keys(), 'Slip and shift grids')
        clean = scores['s0']
        pairs = {p: paired(clean, scores[p]) if p in scores else {'status': 'NC'}
                 for p in card['probes'] if p != 's0'}
        pairs['C4a_target_vs_background'] = paired(scores['C4a_exo_bg_ctrl'], scores['C4a_exo_target_occl'])
        result[mid] = dict(clean=coverage(clean), paired_vs_s0_except_where_named=pairs,
                           slip_marginals=slip(card, scores['C3b_grasp_slip']),
                           quartets=quartets(card['spatial_language_signatures'], scores))
    return dict(manifest_sha256=ledger['manifest_sha256'], ledger_lf_sha256=LEDGER, new_episodes=0, models=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = build()
    path = HERE / 'profiles.json'
    if args.write:
        audit.write(path, result)
    require(result == audit.read(path), 'Profile drift')
    print('policy | clean/100 | tasks >=1,2,3,4,5 /20 | strict/confirmed drops | ABAB, ABBA / both orig strict')
    for name, row in result['models'].items():
        c, d, q = row['clean'], row['slip_marginals'], row['quartets']
        v = q.get('original_both_strict_signatures', {})
        print(name, c['strict'], c['tasks_at_least_1_to_5'], d['strict_among_confirmed'], '/', d['confirmed'],
              'NC' if 'status' in q else (v.get('ABAB', 0), v.get('ABBA', 0), q['original_both_strict_n']))
