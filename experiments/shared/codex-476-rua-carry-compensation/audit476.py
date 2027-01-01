"""Independent tally over the sealed sibling trials, with no calls to score476.

Transport validation and the image/question protocol are shared. Reconstruct the
signed progress, choices and outcomes directly, then use relational aggregation
rather than the main reader's decision, progress, timing or counting helpers.
"""
import argparse
from decimal import Decimal, localcontext
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import queries476 as q
from queries476 import HERE, bank, canonical, digest, need, read

WORDS = ('at_least', 'less_than')
MEASURES = ('strict', 'tolerant', 'nominal20')
DETAILS = (*MEASURES, 'longest_dwell', 'high_loss_ticks', 'outside_ticks', 'lost_after_done', 'peak_um', 'forward_um')


def displacement(trace, line, role):
    # Signed projection onto a unit vector, using the positions *in the images*.
    x, y = line
    k = 4 if role >= 2 else 0
    dx, dy = [trace[145][a] - trace[124][a] for a in (k, k+1)]
    sign = 1 if role in (0, 3) else -1
    with localcontext() as ctx:
        ctx.prec = 55
        delta = Decimal(sign*(x*dx+y*dy)) / Decimal(x*x+y*y).sqrt()
        return dict(um=round(delta), reached=delta >= 65000)


def rebuild(plan, groups, physical, jobs, replies):
    # The answer list is in header order; the physical table is in arm order.
    by_id = {}
    for job, turn in zip(jobs, replies, strict=True):
        key = (job['pair'], job['positive'])
        need(key not in by_id and type(key[1]) is bool and job['header'] == turn['header'] and
             type(turn['value']) is bool and type(turn['ns']) is type(turn['wait_ns']) is int and
             0 < turn['ns'] <= turn['wait_ns'] < 120_000_000_000, 'malformed answer')
        by_id[key] = turn
    need(set(by_id) == {(i,p) for i in range(32) for p in (True,False)}, 'answer coverage')
    result = []
    for n in range(32):
        i, j, lost = (1,6,8,15)[n//8], n//2%4, (2,9)[n%2]
        line = groups[i]['screens'][0]['start']['line_um']
        a, b = physical['units'][2*n:2*n+2]
        grades = []
        for offset, unit in enumerate((a,b)):
            spec = plan['jobs'][2*n+offset]
            need((spec['index'],spec['role'],spec['lost'],spec['patch']) == (i,j,lost,bool(offset)), 'arm order')
            grade = bank.second.judge(unit['motion']['signals'], j, line)
            grades.append({name:grade[name] for name in DETAILS})
        state = displacement(a['motion']['signals'],line,j)
        case = dict(start=i, role=j, lost=lost, progress=state, branches=grades,
                    physical_difference=a['motion']['states'] != b['motion']['states'])
        for label, positive in zip(WORDS,(True,False),strict=True):
            turn = by_id[n,positive]
            enough = turn['value'] if positive else not turn['value']
            case[label] = dict(patch=not enough, correct=enough == state['reached'], ns=turn['ns'], wait_ns=turn['wait_ns'])
        result.append(case)
    return result


def stat(db, word, dose=None):
    where = 'where word=?' + (' and dose=?' if dose else '')
    args = (word,dose) if dose else (word,)
    def row(fields, tail='', params=()):
        rec, = db.execute('select '+fields+' from trials '+where+tail, args+params)
        return dict(rec)
    # The budget has to contain at least one full 50 ms slot after reply.
    out = row('''count(*) as n, sum(patch) patches, sum(correct) progress_correct,
        sum(gen<=350000000) generated_in_time, sum(wait<=350000000) roundtrip_in_time,
        sum(gen) generation_ns, sum(wait) roundtrip_ns, min(wait) least_wait_ns, max(wait) most_wait_ns''',
              " and outcome='strict'")
    for kind in MEASURES:
        out[kind] = row('''sum(a) as no, sum(b) as yes, sum(chosen) as chosen, sum(a or b) possible,
            sum(a<>b) informative, sum(not a and patch and b) rescue, sum(a and patch and not b) harm,
            sum(a and b) as both, sum(not a and not b) neither, sum(b and not a) patch_only,
            sum(a and not b) no_patch_only, sum(case enough when 1 then a else b end) measured_threshold,
            sum((a<>b) and chosen) chosen_on_informative''',' and outcome=?',(kind,))
    return out


def recount(cases):
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    try:
        db.execute('''create table trials(scene,role,dose,word,outcome,enough,patch,correct,gen,wait,a,b,chosen,
                      primary key(scene,role,dose,word,outcome))''')
        for r in cases:
            for label in WORDS:
                choice = r[label]
                for kind in MEASURES:
                    a,b = [arm[kind] for arm in r['branches']]
                    db.execute('insert into trials values(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                               (r['start'],r['role'],r['lost'],label,kind,r['progress']['reached'],choice['patch'],
                                choice['correct'],choice['ns'],choice['wait_ns'],a,b,b if choice['patch'] else a))
        result, changes = {}, {}
        for label in WORDS:
            result[label] = stats = stat(db,label)
            need(stats['n']==32, 'missing decision')
            stats['by_missing_ticks'] = {str(d):stat(db,label,d) for d in (2,9)}
            for unit, group in [('starts','scene'),('instructions','scene,role')]:
                rows = db.execute('''select count(*) as n, sum(c) all_progress_correct, sum(s) all_strict
                     from (select min(correct) c, min(chosen) s from trials
                     where outcome='strict' and word=? group by '''+group+')',(label,))
                one, = rows
                stats[unit] = dict(one)
            different, = db.execute('''select sum(k>1),sum(t>1) from (select count(distinct patch) k,
                 count(distinct enough) t from trials where outcome='strict' and word=? group by scene,role)''',(label,))
            changes[label], changed_truth = different
        flips, = db.execute('''select sum(k>1) from (select count(distinct patch) k from trials
                            where outcome='strict' group by scene,role,dose)''')
        return dict(physical_points=len(cases), starts=len({c['start'] for c in cases}), requests=len(cases)//2,
                    executions=sum(len(c['branches']) for c in cases), answers=len(cases)*2,
                    at_threshold=sum(r['progress']['reached'] for r in cases),
                    different_motion=sum(r['physical_difference'] for r in cases),
                    wording_action_flips=flips[0], dose_flips_truth=changed_truth, dose_flips_action=changes,
                    by_dose_um={str(d):[f(r['progress']['um'] for r in cases if r['lost']==d) for f in (min,max)]
                                for d in (2,9)}, main=WORDS[0], results=result, ledger=digest(cases))
    finally:
        db.close()


def audit(expected):
    plan, groups = read(HERE/'plan.json'), bank.original()
    doc = bank.parent.ref.read(HERE/'physical.json.gz')
    cfg, jobs = q.prepare(plan,groups,doc)
    release = read(HERE/'release.json')
    need(cfg == read(HERE/'questions.json') and release['questions'] == digest(cfg) and
         release['physical'] == digest(doc) and release['gate'] == q.GATE and release['actor'] == q.ACTOR and
         release['count'] == 64 and release['code'] == q.source(Path(q.__file__)) and
         release['reader'] == q.source(HERE/'score476.py'), 'wrong registered inputs')
    turns = read(HERE/'turns.json')
    q.check_answers(cfg,jobs,turns)
    cases = rebuild(plan,groups,doc,jobs,turns)
    need(canonical(cases)==canonical(read(HERE/'ledger.json')), 'independent decision table mismatch')
    report = dict(panel='carry-compensation',protocol='carry-xy-compensation-v1',actor=q.ACTOR,
                  evidence=digest(doc),questions=digest(cfg),turns=digest(turns),clock='offline-branch-lookup',
                  online_score=None,qualification_not_policy=True,certified=False,**recount(cases))
    need(digest(report)==expected and canonical(report)==canonical(read(HERE/'report.json')), 'SQL total mismatch')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expect',required=True)
    print('independent report',digest(audit(parser.parse_args().expect)))
