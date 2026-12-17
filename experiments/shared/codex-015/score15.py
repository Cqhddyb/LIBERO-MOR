"""Read-only public checks by default. Use --write to generate the paired CSVs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

from events15 import EVENTS, STEPS, WINDOWS, timeline

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-013','codex-012')]
from physical import dropped
from protocol12 import groups
from summarize import CELLS, MODELS, hashes, report


def read(path):
    return json.loads(path.read_bytes())


def checked(root, stage):
    files = {f'{m}-{i}-{j}' for i,j in groups(stage) for m in MODELS}
    assert {f.stem for f in root.glob('*.json')} == files
    audit = sorted((root/'audit.txt').read_text().splitlines())
    expected = []
    data = []
    for m in MODELS:
        for i,j in groups(stage):
            stem = f'{m}-{i}-{j}'
            raw = (root/(stem+'.json')).read_bytes()
            doc = json.loads(raw)
            old = read(HERE.parent / 'codex-014' / stage / (stem+'.json'))
            assert doc['name'] == m and doc['index'] == j
            assert all(doc[k] == old[k] for k in ('name','task','index','policy'))
            assert [r['cell'] for r in doc['rows']] == list(CELLS)
            for r,prev in zip(doc['rows'],old['rows'],strict=True):
                cell = r['cell']
                expected.append(f'{stem} {cell} {hashlib.sha256(raw).hexdigest()}')
                link = read(HERE.parent / 'codex-013' / stage / f'{stem}-{cell}.json')
                override = link['checkpoints']['110']['arms']['open8']
                assert all(r[k] == prev[k] for k in ('cell','seed','state','target','h'))
                assert r['seed'] == 60100 + i*100 + j and r['h'] == (10 if m=='smol' else 8)
                assert tuple(r['paths']) == tuple('ABC')
                paths = {}
                for arm,p in r['paths'].items():
                    assert all(p[k] == v for k,v in prev['paths'][arm].items())
                    hashes([p[k] for k in ('policy235','sent235','trace')])
                    if arm == 'A':
                        assert p['policy235'] == p['sent235']
                    trace = bytes.fromhex(p['events'])
                    assert ''.join(str(b & 3) for b in trace[:r['h']+40]) == p['contacts']
                    paths[arm] = timeline(trace,r['h'])
                    assert paths[arm][40]['now']['held'] == p['endpoints']['40']['held']
                b,c = r['paths']['B'],r['paths']['C']
                assert b['events'][:2*r['h']] == c['events'][:2*r['h']]
                assert b['contacts'][:8] == c['contacts'][:8] == override['contacts']
                data.append(dict(model=m, task=i, init=j, cell=cell, confirmed=dropped(override), paths=paths))
    assert audit == sorted(expected), 'incomplete CPU audit or changed records'
    return data


def condition_rows(data):
    for r in data:
        for arm,path in r['paths'].items():
            end = path['end']
            yield dict(model=r['model'],task=r['task'],init=r['init'],cell=r['cell'],
                       confirmed=int(r['confirmed']),arm=arm,
                       **{k+'_first':end['first'].get(k,'') for k in EVENTS},
                       **{k+'_end':int(end['now'][k]) for k in EVENTS})


def count_pair(pairs):
    pairs = list(pairs)
    n = len(pairs)
    c = Counter(pairs)
    gain, loss = c[True,False], c[False,True]
    return dict(n=n,both=c[True,True],B_only=gain,C_only=loss,neither=c[False,False],
                net_pp=round(100*(gain-loss)/n,3) if n else '')


def paired(rows, t, k, mode):
    def yes(r, arm):
        snap = r['paths'][arm][t]
        return k in snap['first'] if mode == 'ever' else snap['now'][k]
    return dict(A=sum(yes(r,'A') for r in rows), B=sum(yes(r,'B') for r in rows),
                C=sum(yes(r,'C') for r in rows),
                **count_pair((yes(r,'B'),yes(r,'C')) for r in rows))


def strata(data):
    for model in MODELS:
        base = [r for r in data if r['model'] == model]
        yield model,'all',base
        yield model,'confirmed',[r for r in base if r['confirmed']]
        yield model,'unresolved',[r for r in base if not r['confirmed']]


def endpoints(data):
    for model,subset,rows in strata(data):
        for t in WINDOWS:
            for k in EVENTS:
                for mode in ('ever','now'):
                    yield dict(model=model,subset=subset,offset=t,event=k,mode=mode,**paired(rows,t,k,mode))


def primary(data):
    for model,subset,rows in strata(data):
        yield dict(model=model,subset=subset,**paired(rows,'end','placed','now'))
        if subset == 'all':
            for task in sorted({r['task'] for r in rows}):
                for keep,tag in ((True,'task'),(False,'omit')):
                    group = [r for r in rows if (r['task']==task) == keep]
                    if group:
                        yield dict(model=model,subset=f'{tag}_{task}',**paired(group,'end','placed','now'))


def timing(data):
    for m,subset,rows in strata(data):
        for arm in 'ABC':
            for k in EVENTS:
                first = [r['paths'][arm]['end']['first'] for r in rows]
                times = [r[k] for r in first if k in r]
                yield dict(model=m,subset=subset,arm=arm,event=k,n=len(rows),reached=len(times),
                           unreached=len(rows)-len(times),median_steps_if_reached=median(times) if times else '')


def main():
    if not __debug__:
        raise RuntimeError('Do not use -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    root = HERE / args.stage
    data = checked(root,args.stage)
    for name,fn in [('conditions',condition_rows),('primary',primary),('events',endpoints),('timing',timing)]:
        path = root / (name+'.csv')
        content = report(fn(data))
        if args.write:
            path.write_bytes(content.encode())
        else:
            assert path.read_text(encoding='utf8') == content, path
    print(args.stage,len(data)*3,'trajectories,',len(data)*3*STEPS,'autonomous steps')


if __name__ == '__main__':
    main()
