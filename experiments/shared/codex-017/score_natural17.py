"""Recompute from public sparse contact maps, the 007 bit stream and the 004 manifest."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-007', 'codex-016')]
from report import decode, MODELS, CELLS
from score16 import first_run, report
from release_scores import release_scores


def evaluate(old, audit, guide):
    decode(old)
    names, target = audit['names'], old['target']
    assert names == [guide['A'],guide['B']] and target == guide['target'] == guide[old['cell'][-1]]
    assert audit['cell'] == old['cell'] and audit['steps'] == 280
    assert (audit['initial'], audit['actions'], audit['done']) == (old['handover_hash'],old['actions_hash'],old['source_done'])
    events = [v for n, v in old['runs'] for _ in range(n)]
    masks = [audit['masks'].get(str(t), {}) for t in range(1,281)]
    assert sum(map(bool, masks)) == len(audit['masks'])
    for event, frame in zip(events, masks, strict=True):
        assert bool(event & 32768) == bool(frame)
        assert all(type(v) is int and v in (1,2,3) and k for k, v in frame.items())
        for j, name in enumerate(names):
            assert bool(event & (2 << (7*j))) == (name in frame)
    goal = [bool(v & (32 << (7 * names.index(target)))) for v in events]
    strict = [g and not f for g,f in zip(goal,masks,strict=True)]
    loose = [g and not (f.keys() - {'basket_1'}) for g,f in zip(goal,masks,strict=True)]
    end = release_scores(goal[-10:], masks[-10:], target=target, allowed_receivers={'basket_1'})
    assert end['strict'] == old['stable'] == all(strict[-10:])
    assert end['relaxed'] == all(loose[-10:])
    first = first_run(loose)
    r = dict(inside=int(all(goal[-10:])), strict=int(end['strict']), relaxed=int(end['relaxed']),
             relaxed_only=int(end['relaxed_only']), entry=old['t_new'] or '', strict_first=first_run(strict),
             relaxed_first=first, outside_later=int(not all(goal[first:])) if first else '')
    for label, pred in [('target',lambda f: target in f), ('basket',lambda f: 'basket_1' in f),
                        ('other',lambda f: bool(f.keys() - {target,'basket_1'}))]:
        r[label+'_steps'] = sum(map(pred, masks))
        r[label+'_last10'] = sum(map(pred, masks[-10:]))
    for interval in ('whole', 'last10'):
        mm, deg = audit[interval]
        assert math.isfinite(mm) and mm >= 0 and 0 <= deg <= 180
        r[interval+'_mm'], r[interval+'_deg'] = mm, deg
    return r


def records(stage):
    with (HERE.parent/'codex-004/physical_v1.csv').open(encoding='utf8') as f:
        table = {(r['source_task'],int(r['init_index']),r['cell']):r for r in csv.DictReader(f)}
    tasks = sorted({k[0] for k in table})
    groups = [(0,0)] if stage == 'dev' else [(i,j) for i in range(3,7) for j in range(10)]
    expected = {f'{m}-{i}-{j}' for m in MODELS for i,j in groups}
    for line in (HERE/stage/'natural.jsonl').read_bytes().splitlines():
        doc = json.loads(line)
        stem = doc['stem']
        expected.remove(stem)
        model, i, j = stem.split('-')
        i,j = int(i),int(j)
        raw = (HERE.parent/'codex-007'/stage/(stem+'.json')).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == doc['sha']
        for cell, old, audit in zip(CELLS, json.loads(raw)['rows'], doc['rows'], strict=True):
            assert (old['model'],old['source_task'],old['init_index'],old['cell']) == (model,tasks[i],j,cell)
            guide = table[tasks[i], j, cell]
            assert guide['split'] == stage and old['seed'] == 60100+100*i+j
            yield dict(model=model, task=i, init=j, cell=cell, target=old['target'], **evaluate(old,audit,guide))
    assert not expected


def summary(rows):
    for m in MODELS:
        full = [r for r in rows if r['model']==m]
        parts = {'all':full, 'init0_2':[r for r in full if r['init']<3], 'init3_9':[r for r in full if r['init']>=3]}
        for task in sorted({r['task'] for r in full}):
            for keep, prefix in [(True,'task'),(False,'omit')]:
                parts[f'{prefix}_{task}'] = [r for r in full if (r['task']==task)==keep]
        for subset, part in parts.items():
            if not part:
                continue
            counts = {k:sum(bool(r[k]) for r in part) for k in ('entry','inside','strict','relaxed','relaxed_only',
                      'strict_first','relaxed_first','outside_later','target_last10','basket_last10','other_last10')}
            yield dict(model=m, subset=subset, n=len(part), **counts)


def motion(rows):
    for m in MODELS:
        for group in ('strict','relaxed_only','all'):
            sub = [r for r in rows if r['model']==m and (group=='all' or r[group])]
            for interval in ('whole','last10'):
                mm, deg = ([r[interval+'_'+unit] for r in sub] for unit in ('mm','deg'))
                flags = {f'over_{a}mm_or_{b}deg':sum(u>a or v>b for u,v in zip(mm,deg,strict=True))
                         for a,b in ((5,2),(10,5),(20,10))}
                yield dict(model=m, group=group, interval=interval, n=len(sub),
                           median_mm=median(mm) if mm else '', median_deg=median(deg) if deg else '', **flags)


def save(stage, name, rows, write):
    path = HERE / stage / (name+'.csv')
    content = report(rows)
    if write:
        path.write_bytes(content.encode())
    else:
        assert path.read_text(encoding='utf8') == content, path


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    assert __debug__
    rows = list(records(args.stage))
    for name, items in [('conditions',rows),('summary',summary(rows)),('motion',motion(rows))]:
        save(args.stage, 'natural_'+name, items, args.write)
    print(args.stage, len(rows), 'natural runs verified,', len(rows)*280, 'steps')
