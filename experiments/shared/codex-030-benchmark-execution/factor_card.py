"""Render registered development contrasts only after both independent arithmetic checks."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import factor_binding
import factor_binding_witness
import factor_statistics as stats
import factor_witness
from vla_diag_report import ratio, table


LABELS = {
    'coverage_given_A0': 'D1 - D0 at A0', 'coverage_given_A1': 'D1 - D0 at A1',
    'path_given_D0': 'A1 - A0 at D0', 'path_given_D1': 'A1 - A0 at D1',
    'coverage_average': 'Mean D1 - D0', 'path_average': 'Mean A1 - A0',
    'interaction': 'Interaction',
}


def audit(doc):
    path = stats.HERE/'factor_training.json'
    result = stats.report(doc, stats.read(path), stats.digest_file(path))
    arithmetic = factor_witness.verify(doc, result)
    binding = factor_binding.report(doc)
    quartets = factor_binding_witness.verify(doc, binding)
    return result, binding, arithmetic, quartets


def pp(x):
    return f'{100*x:+.2f}' if x else '0.00'


def point(x):
    low, high = x['ci95']
    return f"{pp(x['delta'])} [{pp(low)}, {pp(high)}]"


def primary_row(label, contrast):
    gate, late = contrast['gate'], contrast['1200']
    return (label, pp(contrast['450']['delta']), point(late), pp(contrast['1200_minus_450']['delta']),
            ', '.join(map(pp, late['seed'])), ', '.join(map(pp, late['strata'])),
            'pass' if gate['fit_ok'] else 'fail', 'yes' if gate['same_nonzero_direction'] else 'no',
            gate['response'])


def block_row(run, binding):
    arm, seed, step = run['key']
    controls = run['controls']
    if step:
        c = controls[arm[2:]]
        fit = ratio(c['first']['requested'], c['n']) + (' pass' if c['fit_ok'] else ' FAIL')
    else:
        fit = '; '.join(d+' '+ratio(c['first']['requested'], c['n']) for d,c in sorted(controls.items()))
    v = run['validation']
    orig, swap = (v[k]['all'] for k in ('original', 'swapped'))
    grabs = swap['first']
    return (arm, seed if step else '-', step, fit, ratio(orig['first']['requested'], orig['n']),
            ' / '.join(str(grabs[k]) for k in ('requested', 'partner', 'other', 'none')),
            ratio(orig['strict'], orig['n']), ratio(swap['strict'], swap['n']),
            ratio(run['clean']['strict'], run['clean']['n']),
            ' / '.join(str(binding['all']['outcomes']['four_'+k]['k']) for k in ('first', 'strict', 'joint')))


def render(result, binding):
    effects, n = result['effects'], result['n']
    primary = effects['swapped_requested']
    boot = result['paired_bootstrap']
    failures = ', '.join('/'.join(map(str, key)) for key in result['fit_failures']) or 'none'
    lines = [
        '# Development calibration: what changed after equal-budget training?', '',
        '**Not a leaderboard score.** Causal attribution: `not_identified`. These observations cannot '
        'establish missing pretraining experience or a general architectural limit.', '',
        'D0 kept original layouts. D1 replaced half with swapped demonstrations, changing both views and '
        'supervised actions. A0 kept native attention. A1 blocked visual queries from attending to language '
        'keys, not the reverse. Both began from the same A0-trained weights.', '',
        f"Separate denominators: **{n['validation']:,}** validation requests, **{n['fit']}** training-start "
        f"checks, **{n['clean_sentinel']}** clean sentinels. Each block reused the same 30 validation starts "
        '(three object pairs, ten starts per pair), four requests per start. The two budgets are snapshots '
        'of the same training runs.', '',
        '## Did the policy grasp the requested object first after a swap?', '',
        'First choice means the first stable three-step two-finger grasp. The primary measure counts all '
        '60 swapped requests per block, including no grasp. Differences are '
        'in percentage points. Before any updates, A1 - A0 was **'+point(primary['zero_A1_minus_A0'])+'**. '
        'The interaction is the D1 - D0 contrast at A1 minus that at A0.', '',
        f"Brackets: conditional 95% intervals from {boot['n']:,} paired draws. Seed and object-pair columns "
        f"show 1,200-step differences in order {', '.join(map(str, boot['training_seeds']))} and "
        f"{', '.join(map(str, boot['pairs']))}. Direction requires both budgets, all final seeds and the "
        'final interval to have the same nonzero sign before rounding. Fit must pass in every contributing '
        'run at both budgets. An unidentified response does not mean zero effect.', '',
    ]
    table(lines, ['Contrast', '450', '1,200 [95%]', '1,200 - 450', 'By seed', 'By pair', 'Fit',
                  'Direction', 'Response'],
          [primary_row(label, primary['contrasts'][key]) for key, label in LABELS.items()])
    lines += ['## Did first choice and terminal success move together?', '',
              'Same contrasts at 1,200 steps, plus the initial path gap. A positive collateral difference '
              'means **more requests** with at least three consecutive steps of finger contact with non-target '
              'objects other than the basket. Clean covers 20 sentinels per block, '
              'not the full Core clean score.', '']
    secondary = ('original_requested', 'original_strict', 'swapped_strict', 'clean_strict',
                 'original_other_run3', 'swapped_other_run3')
    rows = [('Initial A1 - A0', *(pp(effects[m]['zero_A1_minus_A0']['delta']) for m in secondary))]
    rows.extend((label, *(pp(effects[m]['contrasts'][k]['1200']['delta']) for m in secondary))
                for k, label in LABELS.items())
    table(lines, ['Contrast', 'Orig. first', 'Orig. strict', 'Swap strict', 'Clean strict',
                  'Orig. collateral', 'Swap collateral'], rows)
    lines += ['## Which training runs passed the fitting control?', '',
              'A pass requires at least 9/12 correct first grasps on training starts and a decrease in '
              'fixed-noise loss. Zero-step D0 and D1 checks overlap: 18 distinct requests, not 24.', '',
              '**Failed controls (arm/seed/step):** '+failures+'. No block is dropped.', '',
              'Swap first: requested / partner / other or simultaneous / none (60 requests). '
              'Four-way: all first choices correct / all endpoints strict / both (30 starts). '
              'The three four-way counts overlap. They do not replace the primary contrast.', '']
    table(lines, ['Path/data', 'Seed', 'Step', 'Fit', 'Orig. first', 'Swap first', 'Orig. strict',
                  'Swap strict', 'Clean', 'Four-way'],
          [block_row(r, b) for r, b in zip(result['runs'], binding['runs'], strict=True)])
    lines += ['Use `factor_statistics.py --full` for all counts, changes relative to each path at zero '
              'updates, intervals and leave-one-out checks. Use `factor_binding.py` for per-source joint '
              'tables. `acceptance.py` verifies the published files; the arithmetic checks do not rerun physics.', '']
    return '\n'.join(lines)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--projection', type=Path, default=stats.HERE/'factor_projection.json')
    args = p.parse_args()
    result, binding, _, _ = audit(stats.read(args.projection))
    sys.stdout.buffer.write(render(result, binding).encode('utf8'))
