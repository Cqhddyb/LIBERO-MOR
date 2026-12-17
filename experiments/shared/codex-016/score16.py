"""Score fixed-budget outcomes and conditional feedback contrasts. Python 3.10+."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'codex-015'
sys.path.insert(0, str(PREV))
from score15 import CELLS, MODELS, STEPS, checked, count_pair, groups, hashes, report, timeline

ARMS = 'ABDEC'
PAIRS = {'visual_self_state':'BE', 'visual_normal_state':'DC',
         'state_self_visual':'BD', 'state_normal_visual':'EC', 'joint':'BC'}
ENDPOINTS = ('strict', 'relaxed', 'touch', 'regrasp', 'relift')


def first_run(flags):
    length = 0
    for i, active in enumerate(flags, 1):
        length = length + 1 if active else 0
        if length >= 10:
            return i
    return ''


def classify(trace, contacts, h):
    assert len(trace) == len(contacts) == STEPS and set(contacts) <= set('01234567')
    ids = list(map(int, contacts))
    for bits, names in zip(trace, ids, strict=True):
        assert bool(bits & 3) == bool(names & 1) and bool(bits & 4) == bool(names)
    endpoint = timeline(trace, h)['end']
    inside = [bool(x & 8) for x in trace]
    loose = [ok and k in (0, 2) for ok, k in zip(inside, ids, strict=True)]
    first = first_run(loose[h:])
    strict = endpoint['now']['placed']
    relaxed = all(loose[-10:])
    assert not strict or relaxed
    assert not relaxed or first
    r = dict(strict=int(strict), relaxed=int(relaxed), relaxed_only=int(relaxed and not strict),
             inside=int(all(inside[-10:])), strict_first=endpoint['first'].get('placed', ''),
             relaxed_first=first, outside_later=int(not all(inside[h+first:])) if first else '')
    for event in ('near', 'touch', 'regrasp', 'relift'):
        r[event] = int(event in endpoint['first'])
        r[event+'_first'] = endpoint['first'].get(event, '')
    for label, bit in [('target', 1), ('basket', 2), ('other', 4)]:
        r[label+'_steps'] = sum(bool(k & bit) for k in ids)
        r[label+'_last10'] = sum(bool(k & bit) for k in ids[-10:])
    assert not r['relaxed_only'] or (r['basket_last10'] and not r['other_last10'] and not r['target_last10'])
    return r


def check_inputs(mixed, prev):
    assert tuple(mixed) == tuple('ABCDE')
    for arm in 'ABC':
        assert all(mixed[arm][k] == prev[arm][k] for k in ('queue','prefix','sent8','observed','shown','next8'))
    a,b,c,d,e = mixed.values()
    assert b['shown'] == b['observed'] == c['observed']
    assert c['shown'] == a['shown'] == a['observed']
    assert d['shown'] == b['shown'][:2] + a['shown'][2:]
    assert e['shown'] == a['shown'][:2] + b['shown'][2:]
    for p in (d,e):
        assert all(p[k] == b[k] for k in ('queue', 'sent8', 'prefix', 'observed'))
        hashes([p[k] for k in ('next8', 'trace', 'policy235', 'sent235')])


def records(stage):
    root = HERE / stage
    baseline = checked(PREV/stage, stage)
    key = lambda v: (v['stem'], v['cell'])
    def indexed(path):
        items = [json.loads(line) for line in path.read_bytes().splitlines()]
        result = {key(e): e for e in items}
        assert len(result) == len(items) == len(baseline)
        return result
    audit = indexed(root/'audit.jsonl')
    old_masks = indexed(PREV/stage/'contacts.jsonl')
    flags = {(x['model'], x['task'], x['init'], x['cell']): int(x['confirmed']) for x in baseline}
    assert {p.stem for p in root.glob('*.json')} == {f'{m}-{i}-{j}' for i,j in groups(stage) for m in MODELS}
    receipt = []
    rows = []
    for path in sorted(root.glob('*.json')):
        model, i, j = path.stem.split('-')
        raw, prior = path.read_bytes(), (PREV/stage/path.name).read_bytes()
        data, old = json.loads(raw), json.loads(prior)
        assert all(data[k] == old[k] for k in ('task','name','index','policy'))
        assert [r['cell'] for r in data['rows']] == list(CELLS)
        for r, ref in zip(data['rows'], old['rows'], strict=True):
            assert all(r[k] == ref[k] for k in ('h','cell','seed','state','target'))
            cell, target, h = r['cell'], r['target'], r['h']
            prev = ref['paths']
            check_inputs(r['paths'], prev)
            a = audit.pop((path.stem, cell))
            masks = old_masks.pop((path.stem, cell))
            assert a['sha'] == hashlib.sha256(raw).hexdigest()
            assert a['prior'] == masks['sha'] == hashlib.sha256(prior).hexdigest()
            assert set(a['audit']) == set(ARMS)
            receipt.append(f"{path.stem} {cell} {a['sha']}")
            confirm = flags[model,int(i),int(j),cell]
            base = dict(model=model, task=int(i), init=int(j), cell=cell, target=target, confirmed=confirm)
            group = {}
            for arm in ARMS:
                p = (prev if arm in prev else r['paths'])[arm]
                physical = a['audit'][arm]
                if arm in prev:
                    assert physical['masks'] == masks['masks'][arm]
                if arm != 'A':
                    assert p['events'][:2*h] == prev['B']['events'][:2*h]
                    assert physical['contacts'][:h] == a['audit']['B']['contacts'][:h]
                trace = bytes.fromhex(p['events'])
                scores = classify(trace, physical['contacts'], h)
                for mask, code, bits in zip(physical['masks'], physical['contacts'][-10:], trace[-10:], strict=True):
                    assert mask.get(target,0) == bits & 3
                    assert all(type(v) is int and 1 <= v <= 3 for v in mask.values())
                    assert int(code) == (target in mask) + 2*('basket_1' in mask) + 4*bool(set(mask)-{target,'basket_1'})
                for interval in ('whole', 'last10'):
                    mm, deg = physical[interval]
                    assert math.isfinite(mm) and mm >= 0 and 0 <= deg <= 180
                    scores[interval+'_mm'], scores[interval+'_deg'] = mm, deg
                group[arm] = dict(**base, arm=arm, **scores, next8=p['next8'])
            rows.append(group)
    assert not audit and not old_masks and sorted(receipt) == sorted((root/'audit.txt').read_text().splitlines())
    return rows


def splits(rows):
    for model in MODELS:
        full = [r for r in rows if r['A']['model'] == model]
        yield model, 'all', full
        for flag, label in [(1, 'confirmed'), (0, 'unresolved')]:
            yield model, label, [r for r in full if r['A']['confirmed'] == flag]
        for task in sorted({r['A']['task'] for r in full}):
            for keep, label in [(True, 'task'), (False, 'omit')]:
                part = [r for r in full if (r['A']['task'] == task) == keep]
                if part:
                    yield model, f'{label}_{task}', part


def summary(data):
    for m, subset, rows in splits(data):
        for arm in ARMS:
            part = [r[arm] for r in rows]
            counts = {k: sum(x[k] for x in part) for k in ('inside','strict','relaxed','relaxed_only','near','touch','regrasp','relift')}
            for k in ('strict_first','relaxed_first','outside_later','basket_steps','other_steps','basket_last10'):
                counts[k+'_n'] = sum(bool(x[k]) for x in part)
            yield dict(model=m, subset=subset, arm=arm, n=len(part), **counts)


def effects(data):
    for m, subset, rows in splits(data):
        for name, (x,y) in PAIRS.items():
            changed = sum(r[x]['next8'] != r[y]['next8'] for r in rows)
            for k in ENDPOINTS:
                c = count_pair((r[x][k], r[y][k]) for r in rows)
                yield dict(model=m, subset=subset, contrast=name, pair=x+'-'+y, outcome=k,
                           changed_next8=changed, gain=c.pop('B_only'), loss=c.pop('C_only'), **c)


def interaction(data):
    for m, subset, rows in splits(data):
        for k in ENDPOINTS:
            vals = [r['B'][k]-r['E'][k]-r['D'][k]+r['C'][k] for r in rows]
            yield dict(model=m, subset=subset, outcome=k, n=len(vals), total=sum(vals),
                       interaction_pp=round(100*sum(vals)/len(vals),3) if vals else '')


def motion(data):
    for m, subset, rows in splits(data):
        if subset != 'all':
            continue
        for arm in ARMS:
            for kind in ('strict', 'relaxed_only', 'all'):
                part = [r[arm] for r in rows if kind == 'all' or r[arm][kind]]
                for interval in ('whole','last10'):
                    mm, deg = ([x[interval+'_'+unit] for x in part] for unit in ('mm','deg'))
                    flags = {f'over_{a}mm_or_{b}deg':sum(u>a or v>b for u,v in zip(mm,deg,strict=True))
                             for a,b in ((5,2),(10,5),(20,10))}
                    yield dict(model=m, arm=arm, group=kind, interval=interval, n=len(part),
                               median_mm=median(mm) if mm else '', max_mm=max(mm,default=''),
                               median_deg=median(deg) if deg else '', max_deg=max(deg,default=''), **flags)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Do not use -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    data = records(args.stage)
    for name, entries in [('conditions', (x for r in data for x in r.values())), ('summary', summary(data)),
                          ('effects', effects(data)), ('interaction', interaction(data)), ('motion', motion(data))]:
        content = report(entries)
        path = HERE / args.stage / (name+'.csv')
        if args.write:
            path.write_bytes(content.encode())
        else:
            assert path.read_text(encoding='utf8') == content, path
    print(args.stage, len(data), 'sets of five,', len(data)*5*STEPS, 'autonomous steps checked')
