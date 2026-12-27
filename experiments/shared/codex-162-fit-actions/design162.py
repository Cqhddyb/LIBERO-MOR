"""Common-noise, disjoint-input design. No physical outcomes or validation data."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-161-fit-contract'))
import contract161 as c
from contract161 import digest, encode, p, require
import vla_diag_forced_actions as score

VERSION = 'teacher-view-actions-v1'
PARENT = '1596c01d45d1f760fa5b89ac196dec2178ea5161d5ecdf19a5289c4a4653279a'
MODELS = (-1,0,1,2)  # -1 is the unmodified A0
SEED = 61621
STARTS = list(range(1,c.N,c.K))
PHASES = c.TICKS[1:]
EDGES = [(64,'close'),(186,'open')]  # Relative to the scored slice 1:235.


@lru_cache(None)
def weights():
    require(digest(c.recount()) == PARENT, 'incomplete codec controls')
    snapshots = p.read(p.HERE/'training.json')
    return {-1:p.net.BACKBONE['model.safetensors'],**{h:r['snapshot'] for h,r in enumerate(snapshots)}}


def ids(h):
    require(type(h) is int and h in MODELS,'unknown arm')
    rows = c.inputs()
    if h == -1:
        return list(range(len(rows)))
    keys = p.pool.selected(h)
    fit = {keys[j] for j,t in p.controls(h)}
    chosen = [i for i,row in enumerate(rows) if tuple(row['sample']['key']) in fit]
    require(len(chosen)==8 and all(p.corpus.target_id(rows[i]['sample']['key']) != h for i in chosen), 'not in fit')
    return chosen


def plan(h, pilot):
    require(type(pilot) is bool,'invalid pilot flag')
    chosen = ids(h)[:1] if pilot else ids(h)[1:]
    return dict(version=VERSION, parent=PARENT, arm=h, weights=weights()[h], pilot=pilot,
                ids=chosen, sources=[digest(c.inputs()[i]) for i in chosen], starts=STARTS,
                seeds=[SEED+t for t in STARTS], horizon=c.K, route='A0', steps=10, ticks=len(PHASES))


def check_result(doc):
    score.validate(doc,PHASES,EDGES)
    for name, r in doc['phases'].items():
        close = name in ('close','lift','carry','lower')
        require(r['sign_ok']==(r['close'] if close else r['n']-r['close']-r['neutral']), 'bad sign tally')
        require(r['abs_error'][6]+1e-9 >= r['n']-r['sign_ok'], 'unit gripper error bound')
    for edge, (left,right) in zip(doc['edges'], [('descend','close'),('lower','release')],strict=True):
        for name, field in [(left,'before'),(right,'after')]:
            r = doc['phases'][name]
            require(edge[field] <= r['sign_ok'] <= r['n']-4+edge[field], 'window disagrees with phase')


def verify(doc,h,pin=None):
    expected = plan(h,pin is None)
    require(pin is None or p.pins_ok(pin), 'invalid pilot commitment')
    require(set(doc)=={'plan','pilot','rows'} and doc['pilot']==pin and encode(doc['plan'])==encode(expected),
            'assignment changed')
    for i,r in zip(expected['ids'],doc['rows'],strict=True):
        require(set(r)==set('index observed noise proposed calls valid score'.split()) and
                all(type(r[k]) is int for k in ('index','calls','valid')) and r['index']==i and
                r['calls']==len(STARTS)==24 and r['valid']==len(PHASES)==234 and
                all(p.pins_ok(r[k]) for k in ('observed','noise','proposed')), 'incomplete record')
        check_result(r['score'])
    return digest(doc)


def join(pilots, rest=None):
    require(type(pilots) is list and len(pilots)==4,'all pilots required')
    pin = digest(pilots)
    records, views, noises = {},{},set()
    batches = [(pilots,None)]
    if rest is not None:
        batches.append((rest,pin))
    for batch,ref in batches:
        for h,doc in zip(MODELS,batch,strict=True):
            verify(doc,h,ref)
            for r in doc['rows']:
                i = r['index']
                teacher = {k:v['zero_motion'] for k,v in r['score']['phases'].items()}
                same = [r['observed'],teacher]
                require(views.setdefault(i,same)==same and (h,i) not in records, 'unmatched input or repeated key')
                records[h,i] = r['score']
                noises.add(r['noise'])
    require(len(noises)==1 and len(records)==(4 if rest is None else 36), 'noise or roster mismatch')
    require(len({s[0] for s in views.values()})==len(views), 'input reused with a new identity')
    return records
