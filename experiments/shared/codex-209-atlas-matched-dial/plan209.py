"""Freeze a distinct horizontal reach panel, then qualify complete three-workspace groups."""
import math
from itertools import product
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-208-atlas-stove-roundtrip'))
import card208 as audit
from card208 import ARMS, H, WALL_NS, encode, g, judge, need, p, read, save, sha

VERSION = 'atlas-matched-dial-v1'
STARTS = tuple(product(('red_coffee_mug','milk'),(2,3),('1','0'),p.ROOMS))
EPS = 1e-6


def task(i):
    need(type(i) is int and 0<=i<len(STARTS),'unregistered start')
    other,layout,initial,room = STARTS[i]
    shift = 110 if room=='study' else 0
    job,text = p.compile_scene(i,other,layout,initial,room,209000+i//3,VERSION,shift)
    job.update(shift_mm=shift,group=i//3)
    job['keys']['screen'] = sha(encode([VERSION,job,'screen']))
    return job,text


def schedule():
    old,marker = p.locked()
    need(marker==audit.PLAN,'unexpected source')
    jobs = [task(i)[0] for i in range(24)]
    for key,n in [('bddl',24),('graph',6)]:
        values = {j[key] for j in jobs}
        need(len(values)==n and values.isdisjoint(j[key] for j in old['jobs']), 'repeated fixture or graph')
    keys = {v for j in jobs for v in j['keys'].values()}
    need(len(keys)==96 and keys.isdisjoint(v for j in old['jobs'] for v in j['keys'].values()),'reused ticket')
    return dict(schema=VERSION,excludes=marker,extra_assets=g.EXTRA,screen_ticks=30,horizon=2*H,handback=H,
                hz=20,wall_ns=WALL_NS,epsilon=EPS,jobs=jobs,pilot=[0,1,2])


def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc)==encode(schedule()),'changed roster')
    return doc,sha(encode(doc))


def indices(k):
    need(type(k) is int and 0<=k<8,'bad group')
    return list(range(3*k,3*k+3))


def triplet(k,starts):
    need(type(starts) is list and len(starts)==3,'incomplete triplet')
    exclusions,columns,height = {},[],[]
    for i,d in zip(indices(k),starts,strict=True):
        job = task(i)[0]
        need(set(d)=={'key','reset','geometry'} and d['key']==job['keys']['screen'],'wrong reset or order')
        r,geo = d['reset'],d['geometry']
        why = audit.screen(job,r)
        if why:
            exclusions[job['room']] = why
        need(set(geo)=={'dial_base','dial_tcp','other_base'} and
             all(type(v) is list and len(v)==3 and all(type(x) is float and math.isfinite(x) for x in v)
                 for v in geo.values()), 'missing position')
        columns.append([r['q'][0],r['q'][-1],*geo['dial_base'][:2],*geo['dial_tcp'][:2]])
        height.append(geo['dial_base'][2])
    spans = [max(x)-min(x) for x in zip(*columns,strict=True)]
    return dict(group=k,rejected=exclusions,spans=spans,z_from_base_m=height,
                eligible=not exclusions and max(spans)<=EPS)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    print(locked()[1])
