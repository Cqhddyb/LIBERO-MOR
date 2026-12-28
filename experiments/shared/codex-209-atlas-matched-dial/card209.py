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


def check(write=False,export=None):
    docs = [read(HERE/'pilot.json')]
    paths = [HERE/f'group{k}.json' for k in range(1,8)]
    present = set(HERE.glob('group*.json'))
    target = HERE/'card.json'
    need(present<=set(paths),'unknown group')
    if present!=set(paths):
        need(not write and not target.exists() and export is None,'no partial panel score')
        for k,path in enumerate(paths,1):
            if path.exists():
                group(k,read(path))
        return report(docs,True)
    docs.extend(map(read,paths))
    doc = report(docs)
    if write:
        save(target,doc)
    need(encode(read(target))==encode(doc),'changed card')
    if export is not None:
        export.mkdir(parents=True)
        for d in docs:
            for row in d['rows']:
                save(export/f"{row['index']}.json",{k:a['motion']['events'] for k,a in row['arms'].items()})
    return doc


def display(doc):
    print('209 |', 'pilot only' if doc['pilot'] else 'panel', '| inspected',doc['inspected'],'| verified motions',
          doc['motions'],'| eligible',doc['eligible'],'| entire triplets',doc['eligible_triplets'])
    print(doc['results']['all'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    d = check(**vars(ap.parse_args()))
    print(sha(encode(d)))
    display(d)
