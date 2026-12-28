"""Compare two opposed post-grant objectives on the same actual continuations."""
import argparse
from pathlib import Path

import plan209 as panel
from plan209 import ARMS, HERE, audit, encode, indices, need, read, save, sha, task, triplet

PLAN = '782936907d915215d519a129dc637a73354a8d44de5a6fb0f23b973d73dbeae9'


def objectives(d):
    """The desired action after hand-back must flip. This does not score an upper model."""
    b = d['branches']
    return dict(restore={k:b[k]['strict_cycle'] for k in ARMS},
                keep={k:b[k]['held_toggle'] and b[k]['minimal'] for k in ARMS})


def group(k,doc):
    need(set(doc)=={'plan','screen','rows'} and doc['plan']==PLAN and type(doc['rows']) is list,'group fields')
    gate = triplet(k,doc['screen'])
    need(len(doc['rows'])==(3 if gate['eligible'] else 0),'incomplete or disallowed group')
    rows = []
    if gate['eligible']:
        for i,row,e in zip(indices(k),doc['rows'],doc['screen'],strict=True):
            job = task(i)[0]
            need(encode(row['reset'])==encode(e['reset']),'unmatched reset')
            d = audit.check_job(job,row)
            need(not d['rejected'],'admission changed')
            rows.append(dict(i=i,room=job['room'],initial=job['initial'],objectives=objectives(d),**d))
    return dict(gate=gate,rows=rows)


def report(docs,pilot=False):
    need(panel.locked()[1]==PLAN and len(docs)==(1 if pilot else 8),'missing group or wrong assignment')
    groups = [group(k,d) for k,d in enumerate(docs)]
    rows = [r for g in groups for r in g['rows']]
    screens = [s for d in docs for s in d['screen']]
    written = [arm for d in docs for r in d['rows'] for arm in r['arms'].values()]
    need(len({s['reset']['end'] for s in screens})==len(screens) and
         len({r['key'] for r in written})==len(written)==3*len(rows),'duplicate reset or motion ticket')
    def summarize(subset):
        return dict(starts=len(subset),eligible=sum(r['eligible'] for r in subset),
                    objectives={goal:{arm:sum(r['objectives'][goal][arm] for r in subset) for arm in ARMS}
                                for goal in ('restore','keep')},
                    native_endpoint={arm:sum(r['branches'][arm]['endpoint'] for r in subset) for arm in ARMS},
                    verified_first=sum(r['branches']['once']['first']['verified'] for r in subset),
                    clean_bystander={arm:sum(r['branches'][arm]['minimal'] for r in subset) for arm in ARMS})
    return dict(schema=panel.VERSION,plan=PLAN,bindings=[sha(encode(d)) for d in docs],pilot=pilot,
                planned=24,inspected=len(screens),eligible=[r['i'] for r in rows if r['eligible']],
                eligible_triplets=[k for k,g in enumerate(groups) if g['rows'] and all(r['eligible'] for r in g['rows'])],
                motions=len(written),replays=len(written),physical_ticks=560*len(written),policy_calls=0,
                wall_ns=sum(r['wall_ns'] for r in written),grants=sum(len(r['grants']) for r in written),
                with_ticks=sum(g['can_act'] for r in written for g in r['grants']),detail=groups,
                results={key:summarize([r for r in rows if key in ('all',r['room'],r['initial'])])
                         for key in ('all','0','1',*panel.p.ROOMS)})


STOPPED = '03ce7ba91b69b2c738dd9e5eaaea3650380869ce85bd7fe13cf1d8b0ba02cf02'


def stopped(doc):
    plan,marker = panel.locked()
    jobs = plan['jobs']
    keys = [j['keys'][arm] for j in jobs for arm in ARMS]
    need(marker==doc['plan']==PLAN and doc['all_score'] is None and len(doc['complete'])==2 and
         doc['unscreened']==[j['keys']['screen'] for j in jobs[3:]] and doc['unissued']==keys[8:] and
         doc['interrupted']==dict(key=keys[7],bddl=jobs[2]['bddl'],primary=False,replayed=False,
             reason='physics warning',warning='WARNING: Nan, Inf or huge value in QACC at DOF 3. The simulation is unstable. Time = 7.2260.'),
         'wrong stop or replacement')
    gate = triplet(0,doc['screen'])
    need(gate['eligible'] and len({x['reset']['end'] for x in doc['screen']})==3,'wrong screen')
    details = []
    for i,row in enumerate(doc['complete']):
        need(encode(row['reset'])==encode(doc['screen'][i]['reset']),'different initial state')
        d = audit.check_job(jobs[i],row)
        details.append(dict(room=jobs[i]['room'],objectives=objectives(d),**d))
    audit.branch(jobs[2],'passive',doc['screen'][2]['reset'],doc['unpaired'])
    need(sha(encode(doc))==STOPPED,'modified archive')
    return dict(gate=gate,controls=details,full_score=None,planned=72,paired=6,unpaired=1,interrupted=1,
                unissued=len(doc['unissued']),unscreened=len(doc['unscreened']),policy_calls=0)


def check_stop(export=None):
    need(not (HERE/'pilot.json').exists() and not (HERE/'card.json').exists() and not list(HERE.glob('group*.json')),
         'closed registration')
    doc = read(HERE/'stopped.json')
    result = stopped(doc)
    if export is not None:
        export.mkdir(parents=True)
        for i,row in enumerate(doc['complete']):
            save(export/f'{i}.json',{a:d['motion']['events'] for a,d in row['arms'].items()})
    return result


def display(doc):
    print('209 | 72 planned: 6 matched + 1 unpaired replay, 1 interrupted, 64 unissued | no overall score')
    for row in doc['controls']:
        print(row['room'],'| passive / once / cycle | restore / keep',
              [[r[arm] for arm in ARMS] for r in row['objectives'].values()])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    display(check_stop(ap.parse_args().export))
