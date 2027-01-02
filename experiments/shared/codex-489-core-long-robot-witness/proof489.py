"""Recount the path evidence from 1-based inclusive event runs, without simulator libraries."""
from __future__ import annotations
from pathlib import Path
import sys
import re

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-487-core-long-request-controls'
sys.path[:0] = [str(HERE), str(PREV)]
import pads487 as pads
from pads487 import c, CUPS
from long487 import (A, B, OVEN, PLATES, OV, WHITE, YELLOW, LEFT, RIGHT, ROOT, REGION,
                     check, digest, encode, read, source, static_files, audit486)

N = 520
TASKS = {'oven':OVEN, 'plates':PLATES}
GOALS = {OVEN:([WHITE],[OV]), PLATES:([YELLOW,WHITE],[LEFT,RIGHT])}
SCHEMA = 'long-core-robot-path-v1'


def schedule(label):
    match = re.fullmatch(r'((oven|plates)[1-9][0-9]?)-(dev|test)', label)
    check(match, 'bad path label')
    return match[1], TASKS[match[2]], [0] if match[3]=='dev' else [1,2,3,4]


def pin(label):
    stem, task, slots = schedule(label)
    static_files()
    starts = pads.references()
    _, rows, _ = source(task, audit486.raw_inputs()[0])
    files = [HERE/name for name in ('proof489.py','robot489.py','motion489.py',stem+'.py')]
    files += [PREV/name for name in ('long487.py','controls487.py','pads487.py','audit_controls487.py')]
    return digest(encode(dict(schema=SCHEMA, label=label, stack=c.STACK,
        files={f.name:digest(f.read_bytes().replace(b'\r\n',b'\n')) for f in files},
        episodes=[[rows[B, i],starts[task,i]] for i in slots])))


def runs(flags):
    check(len(flags)==N and all(type(v) is bool for v in flags), 'not a full flag stream')
    out = []
    for i, v in enumerate(flags, 1):
        if v and out and out[-1][1]==i-1:
            out[-1][1] = i
        elif v:
            out.append([i,i])
    return out


def bits(intervals):
    check(type(intervals) is list, 'intervals')
    seq = [False]*N
    for a,b in intervals:
        check(type(a) is type(b) is int and 1 <= a <= b <= N, 'bad interval')
        seq[a-1:b] = [True]*(b-a+1)
    check(runs(seq)==intervals, 'noncanonical intervals')
    return seq


def first(seq, count=1):
    return next((a+count-1 for a,b in runs(seq) if b-a+1>=count), None)


def assess(task, events):
    targets, receivers = GOALS[task]
    check(set(events)=={'atoms','contact','raised','upright'} and len(events['atoms'])==4, 'event layout')
    a,b,x,y = map(bits,events['atoms'])
    if task==OVEN:
        check(b==y,'different door')
    masks = [{} for _ in range(N)]
    for obj, pair in events['contact'].items():
        check(type(obj) is str and obj.strip() and len(pair)==2 and any(pair), 'contact layout')
        for f, (l,r) in zip(masks,zip(*map(bits,pair))):
            if l or r:
                f[obj] = int(l) + 2*int(r)
    old = [u and v for u,v in zip(a,b)]
    new = [u and v for u,v in zip(x,y)]
    strict = [v and not m for v,m in zip(new,masks)]
    relax = [v and not set(m).difference(receivers) for v,m in zip(new,masks)]
    s = first(strict,10)
    followed = s is not None and s+20<=N
    other = [bool(set(m).difference(targets,receivers)) for m in masks]
    check(set(events['raised'])==set(events['upright'])==set(CUPS), 'both cup postures required')
    cups = {}
    for obj in CUPS:
        up, tall = (bits(events[k][obj]) for k in ('upright','raised'))
        touch = [obj in m for m in masks]
        pinch = [m.get(obj)==3 for m in masks]
        high = [tall[i] and i>=2 and all(pinch[i-2:i+1]) for i in range(N)]
        cups[obj] = dict(touch=first(touch), bilateral3=first(pinch,3), loaded35=first(high),
                         upright_tail=all(up[-10:]), tilted_steps=N-sum(up))
    score = dict(strict=all(strict[-10:]), relaxed=all(relax[-10:]), strict_first=s,
                 relaxed_first=first(relax,10), followed=followed,
                 strict20=all(strict[s:s+20]) if followed else None,
                 goal_first=first(new), goal_maintained=all(new[-10:]),
                 touch_first=first([any(z in m for z in targets) for m in masks]),
                 grasp_first=first([any(m.get(z)==3 for z in targets) for m in masks],3),
                 shortcut_first=first(old), shortcut_strict=all(v and not m for v,m in zip(old[-10:],masks[-10:])),
                 other_run3=first(other,3) is not None, other_steps=sum(other))
    ordered = []
    for target,sub in zip(targets,[x,y]):
        lift = cups[target]['loaded35']
        ordered.append(lift is not None and any(sub[lift:]) and cups[target]['upright_tail'])
    # Sequence is an additional descriptor, never a substitute or new condition on Core strict.
    detail = dict(cups=cups, first_atoms=list(map(first,[a,b,x,y])),
                  tail_atoms=[all(z[-10:]) for z in (a,b,x,y)],
                  loaded_then_subgoal_upright=all(ordered),
                  inside_before_close=(first(x) is not None and first(y) is not None and first(x)<first(y))
                  if task==OVEN else None)
    return dict(score=score, detail=detail)


def review(data, label):
    _,task,slots = schedule(label)
    expected = pads.references()
    check(set(data)=={'schema','label','grant','rows'} and data['schema']==SCHEMA and
          data['label']==label and data['grant']==pin(label), 'unbound batch')
    check([r['slot'] for r in data['rows']]==slots, 'incomplete or duplicate starts')
    for r in data['rows']:
        check(set(r)=={'slot','task','handover','actions','terminal','events','result','trace','replay'} and
              r['task']==task and type(r['slot']) is int and r['handover']==expected[task,r['slot']], 'origin')
        for key in ('actions','terminal','trace','replay'):
            check(re.fullmatch('[0-9a-f]{64}',r[key]), 'bad digest')
        check(r['trace']==r['replay'] and encode(r['result'])==encode(assess(task,r['events'])), 'recount failed')
    return [r['result']['score']['strict'] for r in data['rows']]
