"""Read-only Markdown views of the existing self-check statistics, not another scoring rule."""
from __future__ import annotations

import re

from vla_diag_compare import compare_panels, verified
from vla_diag_motion import motion_report
from vla_diag_stages import need, stage_report


def ratio(k, n):
    need(0 <= k <= n, 'Inconsistent numerator or denominator')
    return f'{k}/{n}' if n else 'no opportunities'


def frac(x):
    return ratio(x['k'], x['n'])


def table(lines, labels, data):
    def row(cells):
        need(len(cells) == len(labels), 'Unexpected table shape')
        return '| ' + ' | '.join(map(str, cells)) + ' |'
    lines.extend([row(labels), row(['---'] * len(labels))])
    lines.extend(row(cells) for cells in data)
    lines.append('')


def identity(card):
    # The adapter controls its name and revision. Never embed arbitrary Markdown or HTML.
    def label(value):
        return re.sub(r'[^a-zA-Z0-9._+:/ -]', '_', value)
    model = card['provenance']['adapter']['interface']
    return f"`{label(model['name'])}` at `{label(model['revision'])}`"


def coverage(diagnostic):
    counts = diagnostic['tasks_at_least_1_to_5']
    if counts is None:
        return 'Task coverage: untested. It requires 20 tasks with five clean starts each.'
    hits = list(diagnostic['clean_hits_by_task'].values())
    need(len(hits) == 20 and counts == [sum(x >= i for x in hits) for i in range(1, 6)], 'Coverage drift')
    return ('Clean tasks with at least **1, 2, 3, 4, 5** successes in five different starts: ' +
            ', '.join(ratio(n, len(hits)) for n in counts) + ', respectively. These are not retries.')


def binding(lines, item):
    lines.extend(['## Which object was grasped first after the swap?', ''])
    if item['status'] != 'evaluated':
        lines.extend(['Binding quartets: ' + item['status'] + '.', ''])
        return
    group = item['all']
    lines.extend([f"All {group['quartets']} complete quartets, not just those that passed both original "
                  f"requests. {group['swapped_trials']} swapped requests:", ''])
    table(lines, ['First stable grasp', 'Strict', 'Not strict'],
          [(k, group['first_grasp'][k]['strict'], group['first_grasp'][k]['not_strict'])
           for k in ('target', 'partner', 'other', 'none')])
    signatures = ', '.join(f'`{k}`: {n}' for k, n in sorted(group['signatures'].items()))
    lines.extend([f"Four-cell signatures: {signatures}. Both originals strict: "
                  f"{ratio(item['both_original_strict']['quartets'], group['quartets'])} quartets.",
                  'Order: original A, original B, swapped A, swapped B. ABAB follows the requested '
                  'identity, ABBA follows the original request-specific slots, and AABB follows one slot. '
                  'These are observed choices, not evidence of a particular internal mechanism.', ''])


def outcomes(lines, card, stages, motion):
    probes = card['probes']
    seen = [p for p in sorted(probes, key=lambda p: (p != 's0', p)) if probes[p]['status'] == 'evaluated']
    lines.extend(['## Where did strict outcomes change?', '',
                  'Each intervention is paired with its own clean start. Gains and losses are counts, '
                  'not percentages. Do not sum probes: clean starts recur.', ''])
    data = []
    for p in seen:
        probe = probes[p]
        stage = stages['by_probe'][p]
        pair = card['diagnostics']['paired_vs_s0'].get(p)
        data.append((f'`{p}`', frac(stage['strict']), pair['gained'] if pair else '-', pair['lost'] if pair else '-',
                     ratio(probe['k_other_run3'], stage['n']), stage['strict_streak_then_terminal_loss'],
                     frac(stage['strict20_given_followed']),
                     ratio(stage['strict20_then_terminal_loss'], stage['strict20_given_followed']['k'])))
    table(lines, ['Probe', 'Strict', 'Gained vs clean', 'Lost vs clean', 'Other contact (3+ consecutive)',
                  'Strict then lost', 'Strict20 / followed', 'Later lost / strict20'], data)
    lines.extend(['Strict then lost counts episodes with an earlier strict window but a non-strict endpoint. '
                  'Strict20 requires 20 more strict steps immediately after that first window. Followed counts only '
                  'those with room for all 20. A follow-up can pass before the final loss.', ''])
    for status, text in [('NC', 'NC (not applicable)'), ('untested', 'Untested')]:
        skipped = [f'`{p}`' for p in sorted(probes) if probes[p]['status'] == status]
        if skipped:
            lines.extend([text + ': ' + ', '.join(skipped) + '.', ''])
    if 'C2_rebind' in seen:
        r = probes['C2_rebind']
        lines.extend(['Rebound requests ending at the old goal (strict): ' +
                      ratio(r['k_default_shortcut_G_old'], r['n_episodes']) + '. This does not establish intent.', ''])
    binding(lines, card['diagnostics']['binding'])
    lines.extend(['## What happened on clean starts?', '',
                  'Rows partition the first stable grasp; columns partition the observed outcome. '
                  'Reaching the goal need not involve a stable grasp.', ''])
    first = stages['by_probe']['s0']['first_by_outcome']
    phases = ('no_target_touch','touch_no_grasp','grasp_no_goal','goal_no_strict_streak','strict_then_lost','strict')
    table(lines, ['First grasp', 'No touch', 'Touch only', 'Grasp, no goal', 'Goal, no strict window',
                  'Strict then lost', 'Strict'], [(k, *[first[k].get(x, 0) for x in phases]) for k in sorted(first)])
    if motion['status'] == 'observed':
        lines.extend(['## Did the same target stay in the grasp during transport?', '',
                      'Transitions count requested objects, not episodes. Transport and three clear frames '
                      'must belong to the same attempt. The final column counts successful episodes without '
                      'any such path. Disengagement does not prove intentional release.', ''])
        rows = []
        for p in seen:
            item = motion['by_probe'][p]
            targets = item['requested_targets']
            rows.append((f'`{p}`', *[frac(targets[k]) for k in ('touched','grasp_given_touch','lift_given_grasp',
                         'transport_given_lift','clear3_given_transport')], item['episodes']['strict_without_any_path']))
        table(lines, ['Probe', 'Touch', 'Grasp / touch', 'Lift / grasp', 'Transport / lift',
                      'Clear / transport', 'Strict without path'], rows)
    else:
        lines.extend(['Motion: not observed. A first grasp and a later goal do not establish carry or release.', ''])
    if 'C3b_grasp_slip' in seen:
        r = stages['by_probe']['C3b_grasp_slip']['recovery']
        lines.extend(['## What happened after a drop?', '',
                      f"Trigger: {ratio(r['n']-r['not_triggered'],r['n'])}. Confirmed / triggered: "
                      f"{frac(r['confirmed_given_trigger'])}. Regrasp / confirmed: {frac(r['regrasp_given_confirmed'])}. "
                      f"Relift / regrasp: {frac(r['relift_given_regrasp'])}. Strict / confirmed: "
                      f"{frac(r['strict_given_confirmed'])}. Strict over all requests: {frac(r['strict_all'])}.", ''])
    if 'C5b_subgoal_interrupt' in seen:
        r = stages['by_probe']['C5b_subgoal_interrupt']['interruption']
        lines.extend(['## What happened after an interruption?', '',
                      f"No first subgoal: {r['not_reached']}. Too late to observe: {r['reached_too_late']}. "
                      f"Undo or loop-back / observed: {frac(r['either_given_visible'])}. "
                      f"Strict / observed: {frac(r['strict_given_visible'])}. Returning need not be an error.", ''])


def differences(lines, diff):
    lines.extend(['## What changed relative to the baseline?', '',
                  f"Matched: {diff['common']}. Baseline only: {diff['before_only']}. "
                  f"Current only: {diff['after_only']}. Counts below use matched starts only.", '',
                  'A gain or loss is a strict endpoint transition. The clean loss column counts only probe '
                  'gains accompanied by a loss on the same clean start. The final two columns restrict to '
                  'requests passing strict20 under both policies.', ''])
    data = []
    for p in sorted(diff['by_probe'], key=lambda p:(p!='s0',p)):
        r = diff['by_probe'][p]
        if not r['common']:
            continue
        s = r['strict']
        retained = r['retained_given_both_strict20']
        cost = r['probe_by_clean_before_after']['01']['10'] if p!='s0' else '-'
        data.append((f'`{p}`', frac(s['before']), frac(s['after']), s['after_only'], s['before_only'], cost,
                     frac(retained['before']), frac(retained['after'])))
    table(lines, ['Probe', 'Baseline', 'Current', 'Gained', 'Lost', 'Gains with clean loss',
                  'Retained before', 'Retained now'], data)
    if diff['task_coverage'] is not None:
        levels = diff['task_coverage']['tasks_with_at_least']
        table(lines, ['Minimum clean successes per task', 'Baseline tasks', 'Current tasks', 'Gained', 'Lost'],
              [(k, frac(levels[k]['before']), frac(levels[k]['after']), levels[k]['after_only'],
                levels[k]['before_only']) for k in ('1','2','3','4','5')])
    recovery = diff['by_probe']['C3b_grasp_slip'].get('recovery')
    if recovery:
        r = recovery['given_both_confirmed']['strict']
        lines.extend([f"Strict after a confirmed drop under both policies: {frac(r['before'])} before, "
                      f"{frac(r['after'])} now. This is a selected subset, not a randomized intervention.", ''])


def render(card, stages, motion, before=None, diff=None):
    meta = card['provenance']
    need(card['card_sha256'] == stages['card_sha256'] == motion['card_sha256'] and
         stages['n'] == motion['n'], 'Mixed report inputs')
    need((before is None) == (diff is None), 'Incomplete baseline')
    lines = ['# VLA-Diag | Local diagnostic card', '', identity(card), '',
             f"Split: **{meta['split']}**. Recorded CPU checks: {stages['n']}. "
             'Not a leaderboard submission. Pace untested. Training history and architectural cause not identified.',
             '', f"Card: `{card['card_sha256']}`", '', f"Manifest: `{meta['manifest_sha256']}`", '']
    if meta['split']=='smoke':
        lines.extend(['**Interface check only.** Do not estimate capability from these examples.', ''])
    lines.extend([coverage(card['diagnostics']), '',
                  'Strict requires the goal and no monitored finger contact over the final ten steps. '
                  'Other contact counts an episode once for at least three consecutive steps with finger contact '
                  'outside the requested targets and allowed receivers. '
                  'NC and untested cases are not scored as failures.', ''])
    outcomes(lines, card, stages, motion)
    if before is not None:
        need(before['card_sha256']==diff['before']['card_sha256'] and
             card['card_sha256']==diff['after']['card_sha256'], 'Mixed comparison inputs')
        lines.extend([f"Baseline: {identity(before)}. Card: `{before['card_sha256']}`", ''])
        differences(lines, diff)
    lines.extend(['This report recomputes statistics from recorded evidence. It does not rerun physics, '
                  'verify checkpoint ownership, or infer why a policy failed.', ''])
    return '\n'.join(lines)


def report(root, before=None):
    card,rows = current = verified(root)
    prior = verified(before) if before is not None else None
    return render(card, stage_report(rows,card), motion_report(rows,card),
                  prior[0] if prior else None, compare_panels(prior,current) if prior else None)
