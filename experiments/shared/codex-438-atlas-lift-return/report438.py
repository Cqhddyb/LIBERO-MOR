"""Read closed qualification batches and explain rejections without changing the qualification rule."""
import argparse
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit438
import lift438
from lift438 import ARMS, canonical, check, digest, group, locked, need, task


def reasons(x, j):
    if x['strict']:
        return []
    out = []
    # Separate process milestones (first missing one only) from independent safety violations.
    if not x['grips']:
        out.append('no_stable_grasp')
    elif not x['first_hold']:
        out.append('no_sustained_height')
    elif not x['first_lowered']:
        out.append('no_low_return_in_grasp')
    elif not x['final20']:
        out.append('lost_after_done' if x['first_done'] else 'no_clear_home_window')
    for name, failure in [('regrasp', x['regrasp']), ('overshoot', x['peak_um'] > (75+60*(j%2))*1000),
                          ('off_axis', x['lateral_um2'] > 20000**2), ('turn', x['angle_mdeg'] > 20000),
                          ('high_loss', x['high_loss_ticks']), ('bystander_touch', x['other_ticks']),
                          ('bystander_motion', x['bystander_shift_um2'] > 5000**2 or x['bystander_angle_mdeg'] > 5000),
                          ('support_loss', x['other_unsupported']), ('collision', x['cross_ticks'])]:
        if failure:
            out.append(name)
    need(out, 'unexplained strict rejection')
    return out


def report(phases):
    plan = locked()
    certified, groups, prior = {}, [], None
    for phase in phases:
        part = check(plan, phase)
        need(canonical(part) == canonical(audit438.audit(phase, prior)), 'judges disagree')
        prior = certified[phase] = digest(part)
        groups.extend(part['groups'])
    groups.sort(key=lambda g: g['index'])
    accepted = [g['index'] for g in groups if g['eligible']]
    active = [g for g in groups if g['matrix']]
    n = len(active)
    need(len(groups) == len({g['index'] for g in groups}) == len({g['screen']['start']['reset'] for g in groups}),
         'duplicate reset')
    matrix = [[sum(g['matrix'][a][j] for g in active) for j in range(4)] for a in range(5)]
    nominal = [sum(g['nominal'][j] for g in active) for j in range(5)]
    counts = Counter()
    problems = []
    for g in active:
        for j, x in enumerate(g['own']):
            why = reasons(x, j)
            counts.update(why)
            if why:
                problems.append(dict(index=g['index'], arm=ARMS[j], reason=why, peak_um=x['peak_um'],
                                     dwell=x['longest_hover'], attempts=len(x['grips']), tolerant=x['tolerant']))
    return dict(reports=certified, design_starts=len(groups), screen_pass=n, measured=5*n, replays=5*n, ticks=1400*n,
                nominal20=nominal, matrix=matrix, assigned=sum(matrix[j][j] for j in range(4)), denominator=4*n,
                tolerant=sum(x['tolerant'] for g in active for x in g['own']),
                wrong=sum(sum(row)-row[j] for j, row in enumerate(matrix[:4])), wrong_denominator=12*n,
                idle_any=sum(any(g['matrix'][-1]) for g in active), idle_denominator=n,
                rejection_counts=dict(counts), rejected=problems,
                excluded_screens=[dict(index=g['index'], reasons=g['excluded']) for g in groups if not g['matrix']],
                eligible=accepted, eligible_requests=4*len(accepted),
                meanings=len({tuple(task.generate(i,j)[0]['semantic']) for i in accepted for j in range(4)}),
                graphs=len({tuple(group(i)['graph']) for i in accepted}),
                surfaces=len({group(i)['graph'][0] for i in accepted}), policy_score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pilot-only', action='store_true')
    cli.add_argument('--expect')
    opt = cli.parse_args()
    summary = report(['pilot'] if opt.pilot_only else ['pilot', 'rest'])
    if opt.expect:
        need(digest(summary) == opt.expect, 'unexpected summary')
    print(digest(summary), canonical(summary))
