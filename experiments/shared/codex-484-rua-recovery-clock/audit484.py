"""Read-only recount. Group by identity and the number of unedited slots, not file offsets."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan484 as reg
from plan484 import HERE, base, old, need, digest, read
import audit483 as a
from audit483 import ALL, same, changes, audit481
from read484 import DESIGN, PHYSICAL, EARLIER


def physical():
    grid, _ = a.physical()
    inputs = reg.prior()
    plan = read(HERE/'plan.json')
    new = base.parent.ref.read(HERE/'physical.json.gz')
    need(digest(plan) == DESIGN and reg.check_table(plan,new,inputs) == PHYSICAL, 'not the released complement')
    clocks = {k:sum(row[k] for row in new['units']) for k in ('wall_ns','camera_ns','replay_ns')}
    for job, row in zip(plan['jobs'],new['units'],strict=True):
        start, role, loss = job['index'], job['role'], job['lost']
        i = (1,6,8,15).index(start)*8 + role*2 + (loss==9)
        d = 8-len(job['proof']['changed'])
        m = row['motion']
        need((i,d) not in grid and job['proof']['changed'] == list(range(146+d,154)) and
             row['replayed'] == digest(m), 'duplicate or unverified arm')
        line = inputs[0][1][start]['screens'][0]['start']['line_um']
        result = base.second.judge(m['signals'], role, line)
        grid[i,d] = dict(result, commands=m['commands'], states=m['states'])
    need(set(grid) == {(i,d) for i in ALL for d in range(9)} and
         len(set(r['commands'] for r in grid.values())) == 288, 'incomplete unique support')
    return grid, clocks


def check_decisions(grid, result, selected, waits, *, trace=False):
    ordinary = {k:v for k,v in result.items() if k!='diagnosis'}
    a.check_choices(grid,ordinary,selected,waits)
    lag = [-(-t//50_000_000) for t in waits]
    open_now = {i for i in ALL if lag[i] <= 7}
    quiet = {i for i in ALL if grid[i,8]['strict']}
    instant = {i for i in ALL if grid[i,0]['strict']}
    available = {i for i in ALL if grid[i,min(lag[i],8)]['strict']}
    categories = dict(passed=(quiet-selected) | (available & selected),
                      missed_rescue=available-quiet-selected, harmful_edit=(quiet-available) & selected,
                      lost_opportunity=instant-quiet-available, neither_immediate_nor_now=ALL-quiet-available-instant)
    lost = categories['lost_opportunity']
    expected = dict(reasons={key:len(s) for key,s in categories.items()}, reachable=len(quiet | available),
                    rescues_available=len(available-quiet), at_risk=len(quiet-available),
                    lost_while_authorized=len(lost & open_now), lost_after_expiry=len(lost-open_now),
                    writes_without_flip=len((open_now & selected)-(quiet ^ available)),
                    fixed_edit_vs_immediate=changes(instant,available,ALL))
    if trace:
        expected['points'] = []
        for i in sorted(ALL):
            tag, = [k for k,group in categories.items() if i in group]
            expected['points'].append(dict(index=i, lag=lag[i], remaining=max(0,8-lag[i]),
                                            applied_slot=lag[i] if i in open_now & selected else 8, reason=tag))
    same(expected, result['diagnosis'], 'different choice/time attribution')


def check(report):
    prior = read(reg.SPARSE/'report.json')
    need(digest(prior) == EARLIER, 'wrong old report')
    a.check(prior)  # recompute the prior clocks, RGB calibration and packet/answer joins
    ledger = read(old.PREV/'ledger.json')
    grid, clocks = physical()
    same(clocks,report['physical_clocks'],'clock drift')
    need(report['camera'] == prior['camera'] and report['actor'] == prior['actor'] and
         report['fresh_questions'] == prior['fresh_questions'] and report['certified'] is False and
         report['online_score'] is None and report['sparse'] == reg.MEASURED and report['plan'] == DESIGN and
         report['original'] == old.EVIDENCE and report['physical'] == PHYSICAL, 'wrong scope')
    frames = base.parent.ref.read(old.PREV/'physical.json.gz')
    stats = read(audit481.HERE/'readings.json')
    fits = read(audit481.HERE/'report.json')['tool']['fits']
    actions = dict(always=ALL, silent=set(), privileged=set(), rgb_fresh=set(), rgb_old=set())
    for i,r in enumerate(ledger):
        if not r['progress']['reached']:
            actions['privileged'].add(i)
        first, second, _ = frames['units'][2*i]['views']
        cut = fits[str(r['start'])]['cut']
        for name,front in (('rgb_old',first),('rgb_fresh',second)):
            if stats[digest([first,front])]['value'] <= cut:
                actions[name].add(i)
        success = {d for d in range(9) if grid[i,d]['strict']}
        same(report['points'][i], dict(start=r['start'],role=r['role'],lost=r['lost'],strict_at=sorted(success),
             rescued_at=sorted(success) if 8 not in success else [],
             harmed_at=sorted(set(range(9))-success) if 8 in success else []), 'wrong per-point window')
    need(set(actions) == set(report['policies']) and len(report['points']) == 32 and
         set(report['model']) == {'at_least','less_than'} and report['lags'] == list(range(9)), 'cohort drift')
    quiet = {i for i in ALL if grid[i,8]['strict']}
    for d in range(9):
        for name, selected in actions.items():
            check_decisions(grid, report['policies'][name][str(d)], selected, [d*50_000_000]*32)
        for lost in (2,9):
            cohort = {i for i in ALL if ledger[i]['lost'] == lost}
            rows = [grid[i,d] for i in cohort]
            def span(key):
                return [f(r[key] for r in rows) for f in (min,max)]
            success = {i for i in cohort if grid[i,d]['strict']}
            expected = dict(strict=changes(quiet, success, cohort), forward_um=span('forward_um'),
                            longest_dwell=span('longest_dwell'), held20=sum(r['longest_dwell']>=20 for r in rows),
                            tolerant=sum(r['tolerant'] for r in rows), nominal20=sum(r['nominal20'] for r in rows))
            same(report['by_loss'][str(d)][str(lost)],expected,'wrong loss layer')
    for word, result in report['model'].items():
        selected = {i for i in ALL if ledger[i][word]['patch']}
        waits = [r[word]['wait_ns'] for r in ledger]
        for d in range(9):
            check_decisions(grid,result['hypothetical'][str(d)],selected,[d*50_000_000]*32)
        check_decisions(grid,result['observed_wait'],selected,waits,trace=True)
        need((result['total_wait_ns'],result['min_lag'],result['max_lag']) ==
             (sum(waits), -(-min(waits)//50_000_000), -(-max(waits)//50_000_000)), 'wrong measured clocks')


if __name__ == '__main__':
    doc = read(HERE/'report.json')
    check(doc)
    print('Independent interval, packet, clock and set recount:', digest(doc))
