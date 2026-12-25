"""Pair motion milestones with strict endpoint changes on verified self-checks."""
from __future__ import annotations

from collections import Counter, defaultdict

from vla_diag_attempts import attempt_report
from vla_diag_compare import compare_panels
from vla_diag_motion import target_summary
from vla_diag_stages import fraction, need

LEVELS = ('missing_touch', 'touch', 'grasp', 'lift', 'transport', 'carried_clear')
OUTCOMES = {(True, True): 'kept', (True, False): 'lost', (False, True): 'gained', (False, False): 'neither'}


def level(row):
    """Deepest milestone reached on every target, not the deepest on any one of them."""
    steps = ('touched', *LEVELS[2:])
    flags = [target_summary(obj, row['score']['horizon']) for obj in row['motion']['targets']]
    need(len(flags) == len(row['primary_targets']) > 0, 'Motion target coverage')
    return next((i for i, step in enumerate(steps) if any(step not in f for f in flags)), len(steps))


def cells(pairs):
    counts, lost_window = Counter(), Counter()
    for a, b in pairs:
        key = OUTCOMES[a['score']['strict'], b['score']['strict']]
        counts[key, level(a), level(b)] += 1
        lost_window[key] += int(not b['score']['strict'] and b['score']['strict_first'] is not None)
    result = {}
    for name in OUTCOMES.values():
        matrix = {u: {v: counts[name, i, j] for j, v in enumerate(LEVELS)} for i, u in enumerate(LEVELS)}
        n = sum(sum(row.values()) for row in matrix.values())
        missing = [sum(row[k] for k in LEVELS[:2]) for row in matrix.values()]
        result[name] = dict(n=n, before_by_after=matrix, missing_grasp_after=fraction(sum(missing), n),
                            lost_grasp=fraction(sum(missing[2:]), n),
                            paths_both=fraction(matrix['carried_clear']['carried_clear'], n),
                            strict_then_lost_after=fraction(lost_window[name], n))
    return result


def check_margins(block, paired, before, after):
    for name, field in zip(OUTCOMES.values(), ('both', 'before_only', 'after_only', 'neither'), strict=True):
        need(block[name]['n'] == paired['strict'][field], 'Paired strict counts disagree')
    for side, attempts in enumerate((before, after)):
        cross = attempts['episodes']['path_by_endpoint']
        need(attempts['episodes']['n'] == paired['common'], 'Unequal motion coverage')
        for terminal in (True, False):
            paths = 0
            for flags, name in OUTCOMES.items():
                if flags[side] == terminal:
                    matrix = block[name]['before_by_after']
                    paths += (sum(row['carried_clear'] for row in matrix.values()) if side else
                              sum(matrix['carried_clear'].values()))
            group = cross['all_targets']
            need(paths == (group['terminal'] if terminal else group['never_strict'] + group['lost']),
                 'Paired path counts disagree')
    need(sum(g['strict_then_lost_after']['k'] for g in block.values()) ==
         sum(g['lost'] for g in after['episodes']['path_by_endpoint'].values()), 'Strict window count disagrees')


def report(before, after):
    """Both bundles must come from verified() or a validated projection."""
    reports = [attempt_report(*panel) for panel in (before, after)]
    need(before[0]['probes'].keys() == after[0]['probes'].keys(), 'Unmatched probe lists')
    diff = compare_panels(before, after)
    out = dict(schema='vla-diag-attempt-changes-v1', official=False, attribution='not_identified',
               split=diff['split'], manifest_sha256=diff['manifest_sha256'], common=diff['common'],
               before_card_sha256=reports[0]['card_sha256'], after_card_sha256=reports[1]['card_sha256'],
               before_motion=reports[0]['status'], after_motion=reports[1]['status'], by_probe=None)
    if any(r['status'] != 'observed' for r in reports):
        return dict(out, status='not_observed')
    out.update(status='observed', by_probe={})
    groups = defaultdict(list)
    left, right = ({r['episode_id']: r for r in panel[1]} for panel in (before, after))
    for uid in left.keys() & right.keys():
        a, b = left[uid], right[uid]
        need(all(a[k] == b[k] for k in ('task_uid', 'init_index', 'probe', 'pair_group_id', 'primary_targets'))
             and a['score']['horizon'] == b['score']['horizon'], 'Mismatched target, start or budget')
        groups[a['probe']].append((a, b))
    for p, paired in diff['by_probe'].items():
        pairs = groups[p]
        need(len(pairs) == paired['common'], 'Motion pair coverage')
        item = out['by_probe'][p] = {k: paired[k] for k in ('common', 'before_status', 'after_status')}
        if not pairs:
            continue
        item['all'] = cells(pairs)
        check_margins(item['all'], paired, *(r['by_probe'][p] for r in reports))
        for name, multi in [('single', False), ('multiple', True)]:
            item[name] = cells([(a, b) for a, b in pairs if (len(a['primary_targets']) > 1) == multi])
    return out


def render(data):
    from vla_diag_report import frac, table
    lines = ['# Motion on matched requests', '', f"Before: `{data['before_card_sha256']}`",
             f"After: `{data['after_card_sha256']}`", '']
    if data['status'] != 'observed':
        return '\n'.join(lines + [f"Motion before: {data['before_motion']}. After: {data['after_motion']}. "
                                   'Paired motion counts require two instrumented runs.', ''])
    lines += ['Rows are changes in terminal strict success. Each request counts once. Motion refers to '
              'milestones reached on every requested target, not a required success path.', '',
              'Missing grasp: at least one target lacked a stable grasp after the update. New gap: all '
              'were grasped before, not all after. Both paths: every target was transported and cleared '
              'within one attempt on both runs. An earlier strict window can be lost on the new run.', '']
    rows, stages = [], []
    skipped = []
    for p in sorted(data['by_probe'], key=lambda k: (k != 's0', k)):
        item = data['by_probe'][p]
        if not item['common']:
            skipped.append(f"- `{p}`: {item['before_status']} to {item['after_status']}")
            continue
        for group in (('all', 'single', 'multiple') if p == 's0' else ('all',)):
            for name in ('lost', 'gained'):
                x = item[group][name]
                rows.append((p, group, name, x['n'], *(frac(x[k]) for k in
                             ('missing_grasp_after', 'lost_grasp', 'paths_both', 'strict_then_lost_after'))))
                if x['n']:
                    matrix = x['before_by_after']
                    stages.append((p, group, name, x['n'], *(sum(row[k] for row in matrix.values())
                                                           for k in LEVELS)))
    table(lines, ['Probe', 'Targets', 'Change', 'N', 'Missing grasp', 'New gap', 'Both paths',
                  'Strict then lost after'], rows)
    lines += ['The single- and multiple-target rows partition the clean row. Columns above can overlap.', '']
    if stages:
        lines += ['## Last common milestone on the new run', '',
                  'Only nonempty groups. The six columns partition each row. Missing touch means at least '
                  'one requested target was never touched. Clear requires a carry in the same attempt.', '']
        table(lines, ['Probe', 'Targets', 'Change', 'N', 'Missing touch', 'Touch', 'Grasp', 'Lift',
                      'Transport', 'Carry and clear'], stages)
    lines.extend(skipped)
    lines += ['', 'JSON includes all four strict outcomes and each before-by-after matrix. '
              'These counts do not establish cause.', '']
    return '\n'.join(lines)
