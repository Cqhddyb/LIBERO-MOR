"""Offline checks for signed, matched round-trip controls. No action or model dispatch."""
import argparse
import math
from pathlib import Path

import plan208 as p
from plan208 import ARMS, HERE, WALL_NS, encode, g, judge, need, read, save, sha

PLAN = 'c2d210970bfd8c95bcaf9ce24ce3a5e0e9aab5ec57e13bfe6b69a578c983dc39'
H = judge.HALF


def screen(job, r):
    need(set(r)=={'trace','end','q','states','cross','background','mm','deg'} and
         g.digest(r['trace']) and g.digest(r['end']) and len(r['q'])==31 and
         all(type(v) is float and math.isfinite(v) for v in r['q']) and
         r['states']==''.join(map(judge.state,r['q'])) and
         all(type(r[k]) is bool for k in ('cross','background')) and
         all(type(r[k]) is float and 0<=r[k]<math.inf for k in ('mm','deg')),'invalid reset')
    return [k for k,bad in [('initial',r['states']!=job['initial']*31),('limit',min(r['q'])<-.005 or max(r['q'])>2.1),
                            ('contact',r['cross']),('background',r['background']),('translation',r['mm']>5),
                            ('rotation',r['deg']>5)] if bad]


def grants(arm):
    need(arm in ARMS, 'unknown arm')
    return [dict(start=i*H,limit=(i+1)*H,end=(i+1)*H,reason='completed',remaining=(1-i)*H,
                 returned=True,can_act=i==0) for i in range(ARMS.index(arm))]


def branch(job, arm, reset, d):
    need(set(d)=={'key','motion','grants','wall_ns','replay'} and d['key']==job['keys'][arm] and
         encode(d['grants'])==encode(grants(arm)) and type(d['wall_ns']) is int and 0<d['wall_ns']<WALL_NS,
         'wrong ticket, budget or grant')
    m = d['motion']
    need(set(m)=={'start','prefix','states','commands','angles','end','events','q_end'} and
         m['start']==reset['end'] and set(m['prefix'])=={'states','commands'} and
         all(g.digest(k) for k in [m['end'],m['states'],m['commands'],m['angles'],*m['prefix'].values()]) and
         d['replay']==sha(encode(m)), 'changed replay')
    events = m['events']
    judge.score(job['initial'],events)
    need(judge.state(m['q_end'])==events['truth'][-1],'wrong terminal state')
    return events


def check(i,row):
    return check_job(p.compile_task(i)[0],row)


def check_job(job,row):
    i = job['index']
    need(set(row)=={'index','bddl','reset','arms'} and type(row['index']) is int and row['index']==i and
         row['bddl']==job['bddl'] and type(row['arms']) is dict,'wrong slot')
    why = screen(job,row['reset'])
    if why:
        need(not row['arms'], 'actions after a failed reset')
        return dict(rejected=why,eligible=False)
    arms = row['arms']
    need(set(arms)==set(ARMS),'incomplete controls')
    events = {k:branch(job,k,row['reset'],arms[k]) for k in ARMS}
    need(arms['once']['motion']['prefix']==arms['cycle']['motion']['prefix'],'mismatched skill history')
    return dict(rejected=[],**judge.qualify(job['initial'],events))


def report(rows, pilot=False):
    plan,pin = p.locked()
    need(pin==PLAN and type(rows) is list and len(rows)==(3 if pilot else len(plan['jobs'])), 'wrong batch')
    detail = [check(i,row) for i,row in enumerate(rows)]
    need(len({r['reset']['end'] for r in rows})==len(rows),'repeated physical state')
    ok = [i for i,r in enumerate(detail) if not r['rejected']]
    measured = [d for r in rows for d in r['arms'].values()]
    need(len({r['key'] for r in measured})==len(measured)==3*len(ok),'reused or incomplete ticket')
    groups = {}
    for i in ok:
        job = plan['jobs'][i]
        for name in ('all',job['room'],'-'.join(job['actions'])):
            groups.setdefault(name,[]).append(i)
    def counts(ids):
        out = dict(starts=len(ids),eligible=sum(detail[i]['eligible'] for i in ids))
        for arm in ARMS:
            values = [detail[i]['branches'][arm] for i in ids]
            out[arm] = {k:sum(v[k] for v in values) for k in
                        ('endpoint','endpoint_without_cycle','strict_cycle','held_toggle','minimal','no_switch')}
            for phase in ('first','second'):
                out[arm][phase] = {k:sum(v[phase][k] for v in values)
                                   for k in ('touch_by_onset','terminal','clear','verified')}
        return out
    return dict(plan=pin,rows=sha(encode(rows)),pilot=pilot,planned=24,inspected=len(rows),admitted=ok,
                excluded={str(i):r['rejected'] for i,r in enumerate(detail) if r['rejected']},
                motions=len(measured),replays=len(measured),policy_calls=0,control_ticks=len(measured)*2*H,
                wall_ns=sum(d['wall_ns'] for d in measured),grants=sum(len(d['grants']) for d in measured),
                handbacks_with_ticks=sum(e['can_act'] for d in measured for e in d['grants']),
                eligible=[i for i,r in enumerate(detail) if r['eligible']],detail=detail,
                groups={k:counts(ids) for k,ids in groups.items()})


STOPPED = '38b299e6d3030a7a70fc7fbed4b89b5ee0a3c064cf91b907edf0c6d6eed0568c'


def stopped(doc):
    plan,pin = p.locked()
    jobs = plan['jobs']
    keys = [job['keys'][arm] for job in jobs for arm in ARMS]
    need(pin==doc['plan']==PLAN and doc['assignment']==dict(plan=pin,pilot=None,slots=[0,1,2]) and
         len(doc['complete'])==2 and doc['all_score'] is None and doc['unissued']==keys[8:] and
         doc['interrupted']==dict(key=keys[7],bddl=jobs[2]['bddl'],reason='physics warning',
             warning='WARNING: Nan, Inf or huge value in QACC at DOF 0. The simulation is unstable. Time = 7.2440.',
             primary=False,replayed=False),'unmatched stop or changed denominator')
    detail = [check(i,row) for i,row in enumerate(doc['complete'])]
    need(all(not r['rejected'] for r in detail),'missing matched arms')
    # The study passive motion was independently replayed; its full reset was never sealed as a group.
    last = doc['unpaired']
    start = last['motion']['start']
    need(g.digest(start) and len({start,*(r['reset']['end'] for r in doc['complete'])})==3, 'wrong start')
    branch(jobs[2],'passive',{'end':start},last)
    need(sha(encode(doc))==STOPPED,'original stop changed')
    return dict(full_score=None,control_comparisons=detail,planned=72,complete_groups=2,paired_motions=6,
                verified_unpaired=1,interrupted=1,unissued=len(keys[8:]),policy_calls=0)


def check_stop(export=None):
    need(not any((HERE/f).exists() for f in ('pilot.json','rest.json.gz','card.json')), 'closed registration')
    doc = read(HERE/'stopped.json')
    result = stopped(doc)
    if export is not None:
        export.mkdir(parents=True)
        for i,row in enumerate(doc['complete']):
            save(export/f'{i}.json',{a:d['motion']['events'] for a,d in row['arms'].items()})
    return result


def display(doc):
    print('208 | 72 planned: 6 matched + 1 unpaired replay, 1 interrupted, 64 unissued | no overall score')
    for i,row in enumerate(doc['control_comparisons']):
        print(p.STARTS[i][-1], 'passive / once / cycle, endpoint vs verified cycle:',
              [(row['branches'][k]['endpoint'],row['branches'][k]['strict_cycle']) for k in ARMS])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export',type=Path)
    display(check_stop(parser.parse_args().export))
