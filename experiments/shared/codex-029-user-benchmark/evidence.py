"""Existence witnesses for non-identifiability; never match a real VLA to a toy weight vector."""

import sys
from collections import Counter
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / 'scripts'), str(HERE.parent / 'codex-027-rua-dev')]
import profiles
from profiles import audit
from vla_diag import binding_counts, need

# (requested identity, swap bit), in the frozen quartet order. Correct slot = identity XOR swap.
CASES = ((0, 0), (1, 0), (0, 1), (1, 1))


def signature(weights):
    def grasp(x, z):
        features = (1, x, z, x * z)
        slot = int(sum(a * b for a, b in zip(features, weights)) >= 0)
        return 'AB'[slot ^ z]

    return ''.join(grasp(x, z) for x, z in CASES)


def calibration():
    report = {}
    for name, width in [('additive', 3), ('interaction', 4)]:
        signatures = Counter(signature(w) for w in product(range(-2, 3), repeat=width))
        report[name] = dict(n_parameter_vectors=sum(signatures.values()))
        for exposure, indices in [('original_only', (0, 1, 0, 1)), ('balanced', (0, 1, 2, 3))]:
            losses = {s: sum(s[i] != 'ABAB'[i] for i in indices) for s in signatures}
            minimum = min(losses.values())
            opt = {s: n for s, n in signatures.items() if losses[s] == minimum}
            scores = [sum(a == b for a, b in zip(s, 'ABAB')) for s in opt]
            report[name][exposure] = dict(
                n_train=4,
                train_errors=minimum,
                minimizing_weights_by_signature=opt,
                correct_range_out_of_four=[min(scores), max(scores)],
            )
    return report


def matched():
    def index(mid):
        rows = audit.frozen_card(mid)['spatial_language_signatures']['quartets']
        return {(q['task_uid'], q['init_index']): q for q in rows}

    names = ('pi0_fast', 'cogact')
    maps = {m: index(m) for m in names}
    keys = sorted(maps[names[0]])
    need(len(keys) == 25 and keys == sorted(maps[names[1]]), 'Not the same quartet grid')

    def label(q, key):
        x = q['cells'][key]
        return ('target' if x == key[-1] else 'partner' if x in ('A', 'B') else x) + (
            '+strict' if q['strict_outcomes'][key] else '+failed'
        )

    def tab(ids):
        events = Counter()
        counts = {
            m: binding_counts(dict(status='evaluated', quartets=[maps[m][i] for i in ids]))['all']
            for m in names
        }
        for i in ids:
            for k in ('swap_A', 'swap_B'):
                events[' | '.join(label(maps[m][i], k) for m in names)] += 1
        return dict(
            groups=len(ids),
            by_task=dict(Counter(i[0] for i in ids)),
            counts=counts,
            paired_swaps_pi0_fast_then_cogact=dict(events),
        )

    shared = [
        i
        for i in keys
        if all(maps[m][i]['strict_outcomes'][k] for m in names for k in ('orig_A', 'orig_B'))
    ]
    return dict(
        all=tab(keys), both_models_original_both_strict=tab(shared), matched_ids=[list(i) for i in shared]
    )


def build():
    baseline = profiles.build()
    need(baseline == audit.read(profiles.HERE / 'profiles.json'), 'Frozen profile mismatch')
    models = {}
    for mid, profile in baseline['models'].items():
        card = (
            audit.frozen_card(mid)
            if mid in audit.BASE
            else audit.read(profiles.ARCHIVE / f'diagnostic_card_{mid}.json')
        )
        d = binding_counts(card['spatial_language_signatures'])
        if d['status'] == 'evaluated':
            need(
                d['all']['signatures'] == profile['quartets']['all_signatures']
                and d['both_original_strict']['signatures']
                == profile['quartets']['original_both_strict_signatures']
                and len(d['by_task']) == 5
                and all(x['all']['quartets'] == 5 for x in d['by_task'].values()),
                'Grid',
            )
        models[mid] = d
    return dict(
        ledger=profiles.LEDGER,
        models=models,
        new_episodes=0,
        toy_only=calibration(),
        matched=matched(),
        conclusion='training_coverage_vs_architecture_not_identified',
    )


if __name__ == '__main__':
    result = build()
    if '--write' in sys.argv:
        audit.write(HERE / 'evidence.json', result)
    need(result == audit.read(HERE / 'evidence.json'), 'Evidence drift')
    print(result['toy_only'])
    for mid, d in result['models'].items():
        print(mid, d.get('both_original_strict', d))
