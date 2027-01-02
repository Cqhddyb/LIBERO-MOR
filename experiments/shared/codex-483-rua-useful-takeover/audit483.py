"""Independent set-based recount of the five physical choices per hand-back.

Use the interval judge, the source exclusion checks and a separate reconstruction
of the leave-start-out RGB decision. No model or simulator imports.
"""
from fractions import Fraction
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-481-rua-camera-age')]
import plan483 as p
from plan483 import canonical, digest, need, read
import audit481
import read483 as main

ALL = set(range(32))
LEGS = (0, 1, 4, 7, 8)


def same(a, b, name):
    need(canonical(a) == canonical(b), name)


def physical():
    old, groups, table = p.original()
    plan = read(HERE/'plan.json')
    addon = p.base.parent.ref.read(HERE/'physical.json.gz')
    need(digest(plan) == main.DESIGN and p.verify_table(plan, addon, (old,groups,table)) == main.PHYSICAL,
         'changed physical inputs')
    clocks = {k:sum(u[k] for u in addon['units']) for k in ('wall_ns','camera_ns','replay_ns')}
    by_id = {}
    for design, doc in ((plan, addon), (old, table)):
        for job, row in zip(design['jobs'], doc['units'], strict=True):
            i = (1, 6, 8, 15).index(job['index'])*8 + 2*job['role'] + int(job['lost'] == 9)
            lag = 0 if job.get('patch') else 8 if 'patch' in job else 154-len(job['proof']['changed'])-146
            line = groups[job['index']]['screens'][0]['start']['line_um']
            m = row['motion']
            score = p.base.second.judge(m['signals'], job['role'], line)
            need((i, lag) not in by_id and row['replayed'] == digest(m), 'duplicate or unverified cell')
            by_id[i, lag] = dict(score, commands=m['commands'], states=m['states'])
    need(set(by_id) == {(i, t) for i in ALL for t in LEGS}, 'incomplete support')
    return by_id, clocks


def changes(a, b, cohort):
    a, b = a & cohort, b & cohort
    return dict(n=len(cohort), hits=len(b), fallback=len(a), both=len(a & b), rescue=len(b-a), harm=len(a-b),
                neither=len(cohort-a-b), rescue_given_failure=len(b-a)/len(cohort-a) if cohort-a else None,
                harm_given_pass=len(a-b)/len(a) if a else None)


def check_choices(grid, report, patch, waits):
    eligible = {i for i in ALL if waits[i] <= 350_000_000}
    actual = {i:(waits[i]+49_999_999)//50_000_000 if i in patch & eligible else 8 for i in ALL}
    a = {i for i in ALL if grid[i, 8]['strict']}
    b = {i for i in ALL if grid[i, actual[i]]['strict']}
    def differs(field):
        return sum(grid[i, 8][field] != grid[i, actual[i]][field] for i in ALL)
    def tally(field):
        return sum(grid[i, actual[i]][field] for i in ALL)
    result = dict(n=32, patches_requested=len(patch), has_authority=len(eligible),
                  would_write=len(patch & eligible), missing_indices=[], strict_bounds=[len(b),len(b)],
                  strict=changes(a,b,ALL), tolerant=tally('tolerant'), nominal20=tally('nominal20'),
                  by_loss=[len(b & set(range(k,32,2))) for k in (0,1)],
                  requests_both=16-len({i//2 for i in ALL-b}), changed_commands=differs('commands'),
                  changed_states=differs('states'))
    same(report, result, 'different path or conditional denominator')


def check(report):
    previous = audit481.audit(main.CAMERA)
    need(previous['support'] == p.EVIDENCE and report['camera'] == main.CAMERA, 'changed observation panel')
    ledger = read(p.PREV/'ledger.json')
    need(digest(ledger) == read(p.PREV/'report.json')['ledger'], 'missing choices')
    grid, clocks = physical()
    same(clocks, report['physical_clocks'], 'different clocks')
    readings = read(audit481.HERE/'readings.json')
    table = p.base.parent.ref.read(p.PREV/'physical.json.gz')
    rgb = {}
    for i in ALL:
        views = table['units'][i*2]['views']
        for key, pair in [('rgb_fresh', views[:2]), ('rgb_old', [views[0],views[0]])]:
            value = readings[digest(pair)]['absolute']
            rgb[i, key] = int(Fraction(value*1000, 3*256*256) + Fraction(1,2))
    actions = dict(always=ALL, silent=set(), privileged=set(), rgb_fresh=set(), rgb_old=set())
    for i, r in enumerate(ledger):
        if not r['progress']['reached']:
            actions['privileged'].add(i)
        cut = sum(median(Fraction(rgb[j,'rgb_fresh']) for j in ALL if i//8 != j//8 and
                         ledger[j]['progress']['reached'] is ok) for ok in (True,False))/2
        for kind in ('rgb_fresh', 'rgb_old'):
            if rgb[i, kind] <= cut:
                actions[kind].add(i)
        before = grid[i, 8]['strict']
        same(report['points'][i], dict(start=r['start'],role=r['role'],lost=r['lost'],
             strict_at=[d for d in LEGS if grid[i,d]['strict']],
             rescued_at=[d for d in LEGS if grid[i,d]['strict'] and not before],
             harmed_at=[d for d in LEGS if before and not grid[i,d]['strict']]), 'different useful ticks')
    for name, selected in actions.items():
        for d in LEGS:
            check_choices(grid, report['policies'][name][str(d)], selected, [d*50_000_000]*32)
    for word in ('at_least', 'less_than'):
        part = report['model'][word]
        selected = {i for i in ALL if ledger[i][word]['patch']}
        waits = [r[word]['wait_ns'] for r in ledger]
        for d in LEGS:
            check_choices(grid, part['hypothetical'][str(d)], selected, [d*50_000_000]*32)
        check_choices(grid, part['observed_wait'], selected, waits)
        charged = [-(-t//50_000_000) for t in waits]
        need((min(charged), max(charged), sum(waits)) == (part['min_lag'], part['max_lag'], part['total_wait_ns']),
             'different measured waits')
    fallback = {i for i in ALL if grid[i,8]['strict']}
    for d in LEGS:
        for lost in (2, 9):
            group = {i for i in ALL if ledger[i]['lost'] == lost}
            def span(field):
                return [f(grid[i,d][field] for i in group) for f in (min, max)]
            hits = {i for i in group if grid[i,d]['strict']}
            expected = dict(strict=changes(fallback,hits,group), forward_um=span('forward_um'),
                            longest_dwell=span('longest_dwell'), held20=sum(grid[i,d]['longest_dwell']>=20 for i in group),
                            tolerant=sum(grid[i,d]['tolerant'] for i in group),
                            nominal20=sum(grid[i,d]['nominal20'] for i in group))
            same(report['by_loss'][str(d)][str(lost)], expected, 'different physical stratum')


if __name__ == '__main__':
    result = read(HERE/'report.json')
    check(result)
    print('Independent set, timing, RGB and interval recount OK:', digest(result))
