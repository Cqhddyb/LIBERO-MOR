"""Recount registered partial corrections and join sealed offline choices by hand-back ID."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-481-rua-camera-age')]
import plan483 as plan
from plan483 import read, digest, base, canonical, need, valid
import outcomes483 as outcomes
import score481 as age

DESIGN = '767372ceac05da9e0ecaa4f7860d36aab089ae0fb0a4f0aa02477a141e551c47'
PHYSICAL = 'd3714738c2a75e2ba657953340a814a893619dcf167db42fd54f42972d3dfbfe'
CAMERA = '828ac382ce2746e689ff76035908f011e46a789c04b992d1668139b202153b21'


def endpoint(unit, role, line):
    motion = unit['motion']
    samples = motion['signals']
    score = base.task.score(samples, role, line)
    need(score == base.second.judge(samples, role, line), 'interval and chronological judges disagree')
    return outcomes.End(**{k:score[k] for k in ('strict','tolerant','nominal20','forward_um','longest_dwell')},
                        commands=motion['commands'], states=motion['states'])


def load():
    reference = plan.original()
    old, groups, table = reference
    p = read(HERE/'plan.json')
    new = base.parent.ref.read(HERE/'physical.json.gz')
    need(digest(p) == DESIGN and plan.verify_table(p, new, reference) == PHYSICAL, 'wrong late support')
    points = []
    for n in range(32):
        job = old['jobs'][2*n]
        row = groups[job['index']]['screens'][0]['start']
        silent, full = table['units'][2*n:2*n+2]
        arms = {0: full, 8: silent}
        for i, lag in enumerate(plan.DELAYS, start=3*n):
            need((p['jobs'][i]['pair'], p['jobs'][i]['proof']['lag']) == (n, lag), 'not matched')
            arms[lag] = new['units'][i]
        ends = {d: endpoint(u, job['role'], row['line_um']) for d, u in arms.items()}
        points.append(outcomes.Point(job['index'], job['role'], job['lost'], ends))
    outcomes.validate(points)
    return points, {k:sum(u[k] for u in new['units']) for k in ('wall_ns','replay_ns','camera_ns')}


def card(points, answers):
    need(set(answers) == {(i, p) for i in range(32) for p in (True, False)}, 'wrong decisions')
    results = {}
    for positive, word in age.base.POLARITY.items():
        rows = [answers[n, positive] for n in range(32)]
        choices = [age.card.choose(r['value'], positive) for r in rows]
        results[word] = outcomes.response(points, choices, [r['wait_ns'] for r in rows])
    return results


def context(actor):
    return dict(panel='partial-patch', actor=actor, plan=DESIGN, original=plan.EVIDENCE, physical=PHYSICAL,
                fresh_questions=age.FRESH, starts=4, requests=16, handoffs=32, existing=64, additional=96,
                lags=list(outcomes.GRID), certified=False, online_score=None, hz=20)


def example():
    points, times = load()
    need(digest(age.example()) == CAMERA, 'camera or answer ledger changed')
    _, jobs, original, answers = age.registered()
    refs, _ = age.check_views(jobs)
    tool, _ = age.decisions(refs, original, read(age.HERE/'readings.json'))
    for p, before in zip(points, original, strict=True):
        need((p.start, p.role, p.lost) == (before['start'], before['role'], before['lost']) and
             all(p.ends[d].strict is before['branches'][i]['strict'] for i, d in enumerate((8, 0))),
             'wrong hand-back alignment')
    choices = dict(always=[True]*32, silent=[False]*32,
                   privileged=[not r['progress']['reached'] for r in original],
                   rgb_fresh=tool['fresh'], rgb_old=tool['old'])
    comparisons = {k:outcomes.by_lag(points, v) for k, v in choices.items()}
    return dict(context(age.q.ACTOR), camera=CAMERA, physical_clocks=times, model=card(points, answers),
                policies=comparisons, **outcomes.measurements(points))


def external(ledger, actor, seal):
    """An externally registered supervisor on the original 476 *fresh* packets only."""
    need(valid(actor) and actor != age.q.ACTOR and digest(ledger) == seal, 'expected a new sealed actor')
    age.base.external(ledger, actor, age.FRESH, plan.EVIDENCE)
    _, jobs, _, _ = age.panel.controls()
    replies = {(j['pair'], j['positive']):r for j, r in zip(jobs, ledger['answers'], strict=True)}
    points, _ = load()
    return dict(context(actor), input=seal, model=card(points, replies))


def text_card(doc):
    lines = ['16 carry requests, 32 hand-backs. Fixed window: 8 ticks at 20 Hz.',
             'Offline branch lookup, not an online score. Waiting never extends the window.']
    if 'policies' in doc:
        lines.append('Lag | patch ticks | strict /32 | rescues | harms | RGB fresh / old | measured progress rule')
        controls = doc['policies']
        for lag in outcomes.GRID:
            d = str(lag)
            v = controls['always'][d]['strict']
            fresh, old, oracle = [controls[k][d]['strict']['hits'] for k in ('rgb_fresh','rgb_old','privileged')]
            lines.append(f"{lag:3d} | {8-lag:11d} | {v['hits']:10d} | {v['rescue']:7d} | {v['harm']:5d} | "
                         f'{fresh:9d} / {old:3d} | {oracle:2d}')
        lines.append('Lag 0: immediate control. Lag 8: expired, same unmodified continuation.')
    for label, r in doc['model'].items():
        obs = r['observed_wait']
        hits = obs['strict']['hits'] if obs['strict'] is not None else f"unknown, bounds {obs['strict_bounds']}"
        lines.append(f"{label}: observed waits {r['min_lag']}..{r['max_lag']} ticks, within grant "
                     f"{obs['has_authority']}/32, would write {obs['would_write']}/32, strict {hits}/32.")
    return '\n'.join(lines)


if __name__ == '__main__':
    report = example()
    need(canonical(read(HERE/'report.json')) == canonical(report), 'changed report')
    print(text_card(report))
    print('report', digest(report))
