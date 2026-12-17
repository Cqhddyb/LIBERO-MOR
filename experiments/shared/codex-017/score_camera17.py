"""Audit single-image substitutions against 015/016 and count paired outcomes."""
import argparse
import hashlib
import json
import math
from score_natural17 import HERE, release_scores, save
import score16 as prev
from crosscheck15 import recompute

ARMS = 'BFGE'
PAIRS = {'external_wrist_self':'BG', 'external_wrist_normal':'FE',
         'wrist_external_self':'BF', 'wrist_external_normal':'GE', 'joint':'BE'}


def check_views(paths, anchors):
    assert tuple(paths) == tuple('ABCEFG')
    for k in 'ABCE':
        assert set(paths[k]) == {'queue','prefix','sent8','observed','shown','next8'}
        assert all(v == anchors[k][key] for key,v in paths[k].items())
    own, normal = paths['B']['shown'], paths['A']['shown']
    assert len(own) == len(normal) == 5
    for k, indices in [('B',()), ('F',(1,)), ('G',(0,)), ('E',(0,1))]:
        p = paths[k]
        assert p['observed'] == own
        assert all(p[key] == paths['B'][key] for key in ('prefix','sent8','queue'))
        assert p['shown'] == [normal[j] if j in indices else own[j] for j in range(5)]
        if k in 'FG':
            prev.hashes([p[key] for key in ('next8','policy235','sent235','trace')])


def measurements(p, physical, h, target):
    trace = bytes.fromhex(p['events'])
    scores = prev.classify(trace, physical['contacts'], h)
    first, last = recompute(trace, h)
    assert scores['strict'] == last['placed'] and scores['strict_first'] == first.get('placed','')
    for k in ('near','touch','regrasp','relift'):
        assert scores[k+'_first'] == first.get(k,'') and scores[k] == int(k in first)
    masks = physical['masks']
    for frame, bits, code in zip(masks,trace[-10:],physical['contacts'][-10:],strict=True):
        assert frame.get(target,0) == bits & 3
        assert int(code) == (target in frame)+2*('basket_1' in frame)+4*bool(frame.keys()-{target,'basket_1'})
    check = release_scores([bool(x&8) for x in trace[-10:]], masks, target=target, allowed_receivers={'basket_1'})
    assert all(scores[key] == check[key] for key in ('strict','relaxed','relaxed_only'))
    for interval in ('whole','last10'):
        mm, deg = physical[interval]
        assert math.isfinite(mm) and mm >= 0 and 0 <= deg <= 180
        scores[interval+'_mm'], scores[interval+'_deg'] = mm, deg
    return scores


def records(stage):
    baseline = {(g['B']['model'],g['B']['task'],g['B']['init'],g['B']['cell']):g for g in prev.records(stage)}
    root = HERE/stage
    def index(path):
        data = [json.loads(line) for line in path.read_bytes().splitlines()]
        result = {(r['stem'],r['cell']):r for r in data}
        assert len(data) == len(result) == len(baseline)
        return result
    audits, prior = index(root/'audit.jsonl'), index(prev.HERE/stage/'audit.jsonl')
    receipts, rows = [], []
    assert {p.stem for p in root.glob('*.json')} == {k[0] for k in audits}
    for path in sorted(root.glob('*.json')):
        m,i,j = path.stem.split('-')
        raw = path.read_bytes()
        doc = json.loads(raw)
        old = json.loads((prev.PREV/stage/path.name).read_bytes())
        other = json.loads((prev.HERE/stage/path.name).read_bytes())
        assert all(doc[k] == old[k] for k in ('name','task','index','policy'))
        for cell, r, a, b in zip(prev.CELLS,doc['rows'],old['rows'],other['rows'],strict=True):
            assert cell == r['cell'] and all(r[k]==a[k]==b[k] for k in ('cell','target','seed','state','h'))
            key = path.stem,cell
            base = baseline.pop((m,int(i),int(j),cell))
            cpu, ref = audits.pop(key), prior.pop(key)
            assert cpu['sha'] == hashlib.sha256(raw).hexdigest() and cpu['prior'] == ref['prior']
            receipts.append(f"{path.stem} {cell} {cpu['sha']}")
            assert set(cpu['audit']) == set('BFG') and cpu['audit']['B'] == ref['audit']['B']
            anchors = dict(a['paths'], E=b['paths']['E'])
            paths, h = r['paths'], r['h']
            check_views(paths, anchors)
            group = {}
            for k in ARMS:
                p = anchors[k] if k in 'BE' else paths[k]
                phys = (cpu if k in 'FG' else ref)['audit'][k]
                assert p['events'][:2*h] == anchors['B']['events'][:2*h]
                assert phys['contacts'][:h] == ref['audit']['B']['contacts'][:h]
                scores = measurements(p,phys,h,r['target'])
                if k in 'BE':
                    assert all(base[k][name] == v for name,v in scores.items())
                group[k] = dict(model=m,task=int(i),init=int(j),cell=cell,target=r['target'],
                                confirmed=base['B']['confirmed'],arm=k,**scores,next8=p['next8'],
                                external=p['shown'][0],wrist=p['shown'][1])
            rows.append(group)
    assert not baseline and not audits and not prior
    assert sorted(receipts) == sorted((root/'audit.txt').read_text().splitlines())
    return rows


def subsets(rows):
    for model in prev.MODELS:
        sample = [g for g in rows if g['B']['model'] == model]
        yield model, 'all', sample
        for flag, name in [(1,'confirmed'),(0,'unresolved')]:
            yield model, name, [g for g in sample if g['B']['confirmed'] == flag]
        for task in sorted({g['B']['task'] for g in sample}):
            for keep, prefix in [(True,'task'),(False,'omit')]:
                part = [g for g in sample if (g['B']['task']==task)==keep]
                if part:
                    yield model, f'{prefix}_{task}', part


def summary(rows):
    for model, subset, sample in subsets(rows):
        for k in ARMS:
            counts = {key:sum(r[k][key] for r in sample) for key in ('near','touch','regrasp','relift','inside','strict','relaxed','relaxed_only')}
            yield dict(model=model,subset=subset,arm=k,n=len(sample),**counts)


def effects(rows):
    for model, subset, sample in subsets(rows):
        for label,(x,y) in PAIRS.items():
            changes = {'changed_'+k:sum(g[x][k]!=g[y][k] for g in sample) for k in ('external','wrist','next8')}
            for key in prev.ENDPOINTS:
                c = prev.count_pair((g[x][key],g[y][key]) for g in sample)
                yield dict(model=model,subset=subset,contrast=label,pair=x+'-'+y,outcome=key,**changes,
                           gain=c.pop('B_only'),loss=c.pop('C_only'),**c)


def interaction(rows):
    for model, subset, sample in subsets(rows):
        for key in prev.ENDPOINTS:
            total = sum(g['B'][key]-g['G'][key]-g['F'][key]+g['E'][key] for g in sample)
            yield dict(model=model,subset=subset,outcome=key,n=len(sample),total=total,
                       interaction_pp=round(100*total/len(sample),3) if sample else '')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    assert __debug__
    data = records(args.stage)
    for name, items in [('conditions',(x for g in data for x in g.values())),('summary',summary(data)),
                        ('effects',effects(data)),('interaction',interaction(data))]:
        save(args.stage,'camera_'+name,items,args.write)
    print(args.stage,len(data),'paired camera sets verified')
