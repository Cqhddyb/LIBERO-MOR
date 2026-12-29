"""Recount three separately labelled panels. Only sealed controls enter a result."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT/'codex-195-rua-retention-interface'),str(ROOT/'codex-267-atlas-tabletop-witness'),
                str(ROOT.parents[1]/'scripts')]
import independent267 as old
import vla_diag_rua_subgoal_cache as api
from vla_diag_rua_retention import digest,read,require,write


def learned():
    import export195 as real
    plan,rows,ref = real.transfer()
    pin = digest(plan)
    base = real.api.score(plan,pin,rows)
    real.align(base,ref)
    require(base==read(real.HERE/'roundtrip.json')['score'], 'different historical ledger')
    report = api.score(plan,pin,rows)
    for k,item in report['by_order'].items():
        previous = base['by_order'][k]
        require(item['opportunities']==previous['at_return'] and item['lost']==previous['lost'] and
                item['synchronized']==previous['endpoints']['both'], 'not the same local outcomes')
    return dict(source=real.SOURCE,kind='ordered_learned_skills',result=report)


def to_columns(j,receipt):
    streams = receipt['physical']['streams']
    objects = j['scene'].split('--')[2:]
    traces = []
    for name,goal in zip(objects,j['goal'].split('-'),strict=True):
        digits = streams['atoms'][goal]
        masks = streams['fingers'][name+'_1']
        traces.append(''.join(str(int(a)+4*(b!='0')) for a,b in zip(digits,masks,strict=True)))
    return traces


def geometry(jobs,rows,source):
    require(len(rows)==len(jobs)==350 and source==digest(rows), 'geometry receipt drift')
    records = [api.trace(*to_columns(j,r)) for j,r in zip(jobs,rows,strict=True)]
    return dict(source=source,kind='fixed_geometry_segments',starts=len({j['start'] for j in jobs}),
                requests=len(jobs),result=api.summarize(records))


def split():
    check = old.verify(True)
    jobs = old.load(old.HERE/'plan.json.gz',old.ROSTER)['jobs']
    rows = old.load(old.HERE/'pilot.json')+old.load(old.HERE/'rest.json.gz')
    return geometry(jobs,rows,check['receipts'])


def build():
    return dict(schema=api.SCHEMA,ordered=learned(),split=split(),new_motion_trials=0,new_model_calls=0,
                pooled=None,strict_score=None)


def display():
    import independent271
    result = build()
    require(digest(result)==independent271.verify(), 'stale completion evidence')
    learned = result['ordered']['result']['by_order']['all']
    split = result['split']['result']
    import shared271
    shared = shared271.check()['shared']['result']
    print('Subgoal cache | learned first at return / continuous / recovered / lost:',
          *(learned[k] for k in ('opportunities','uninterrupted','recovered','lost')),
          '| false accepts if frozen:',learned['rules']['remember_return']['fp'],
          '| separate split-control misses:',split['rules']['remember_return']['fn'],
          '| separate shared-control recoveries / latching false accepts:',shared['recovered'],
          shared['rules']['latch_any_window']['fp'])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result = build()
    if args.write:
        write(HERE/'first.json',result)
    require(digest(result)==digest(read(HERE/'first.json')),'unbound readback')
    print(digest(result))
    for panel in (result['ordered']['result']['by_order']['all'],result['split']['result']):
        print({k:v for k,v in panel.items() if k!='first_bad_offsets'})
