"""One evaluator-only entry point for physically witnessed two-object Atlas requests.

The public index is a compact projection of existing controller receipts. This
compiler never opens an external task, runs simulation, or scores a model.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re

if __package__:
    from . import vla_diag_atlas as base
    from . import vla_diag_atlas_low as low
    from . import vla_diag_atlas_pack as shared
    from . import vla_diag_atlas_two_bins as sorting
else:
    if __name__ == '__main__':
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_atlas as base
    import vla_diag_atlas_low as low
    import vla_diag_atlas_pack as shared
    import vla_diag_atlas_two_bins as sorting

ROOT = Path(__file__).resolve().parents[1] / 'experiments/shared/codex-231-atlas-joint-catalog'
PIN = '7dd5aeeed91bc0ac599c63eef62d057b156c11eeae95ba921dffc8dbde6b6820'
SCHEMA = 'atlas-joint-catalog-v1'
LAYERS = ('original','low','shared','sorting')
SIZES = dict(original=336,low=164,shared=74,sorting=106)
BRANCHES = ('ap-br','ar-bp')


def require(ok,why):
    if not ok:
        raise ValueError(why)


def canonical(doc):
    return (base.canonical(doc)+'\n').encode()


def sources():
    data = gzip.decompress((ROOT/'sources.json.gz').read_bytes())
    require(sha256(data).hexdigest()==PIN,'wrong source roster')
    source = json.loads(data)
    require(source['schema']=='atlas-joint-sources-v1' and set(source['panels'])==set(LAYERS)==set(source['cards']),
            'unknown source layer')
    return source['panels']


def choose(panel,rows,pilot):
    width = 1 if panel=='shared' else 2
    require(len(rows)==SIZES[panel], 'missing or repeated source requests')
    return rows[:width] if pilot else rows


def atoms(objects,goal):
    """Never infer a container from the short code without the active graph."""
    names = dict(zip('abpr',objects[:4],strict=True))
    result = []
    for source,receiver in goal.split('-'):
        target,dest = names[source],names[receiver]
        plate = dest=='plate'
        result.append(['on' if plate else 'in',target+'_1',dest+('_1' if plate else '_1_contain_region')])
    return result


def compile_entry(layer,ref):
    require(layer in LAYERS and ref['goal'] in (('ar-br',) if layer=='shared' else BRANCHES), 'task type')
    require(all(type(ref[k]) is str and re.fullmatch('[a-f0-9]{64}',ref[k])
                for k in ('bddl','semantic','witness','trace','end','replay')), 'incomplete witness')
    require(type(ref['index']) is int and ref['index']>=0 and type(ref['seed']) is int, 'invalid source')
    name = ref['scene']
    if layer=='shared':
        scene = shared.scene(name)
    else:
        scene = {'original':base,'low':low,'sorting':sorting}[layer].SCENES[name]
    meta,text = scene.compile(ref['init'],ref['goal'])
    for new,old in [('scene_id','scene'),('start_id','start'),('seed','seed'),('goal','goal'),
                    ('request_id','request'),('semantic_id','semantic'),('bddl_sha256','bddl')]:
        require(meta[new]==ref[old],'source identity drift: '+old)
    expected = atoms(scene.objects,ref['goal'])
    require(meta['predicates']==expected and base.sha(base.canonical(sorted(expected)))==ref['semantic'] and
            base.sha(text)==ref['bddl'] and base.sha(text.partition('  (:language')[0])==meta['physical_sha256'] and
            set(meta['slots_mm'])==set(scene.objects) and len(set(scene.objects))==5, 'changed physical task')
    return dict(layer=layer,objects=list(scene.objects),task=meta,
                evidence={k:ref[k] for k in ('index','witness','trace','end','replay')}),text


def validate(entries):
    unique = defaultdict(set)
    groups = defaultdict(list)
    identity = {}
    for d in entries:
        meta,proof,layer = d['task'],d['evidence'],d['layer']
        start = meta['start_id']
        groups[layer,start].append(meta['goal'])
        for k,v in [('request',meta['request_id']),('witness',proof['witness']),('source',(layer,proof['index'])),
                    ('physical goal',(start,meta['semantic_id']))]:
            require(v not in unique[k],'duplicate '+k)
            unique[k].add(v)
        for left,right in [(('scene',meta['scene_id']),(meta['arena'],tuple(d['objects']))),
                           (('entities',meta['arena'],tuple(d['objects'])),meta['scene_id']),
                           (('semantic',meta['semantic_id']),base.canonical(sorted(meta['predicates']))),
                           (('start',start),(meta['scene_id'],meta['init'],meta['seed'],meta['physical_sha256'],
                                             proof['trace'],proof['end'])),
                           (('physical',meta['arena'],meta['seed'],meta['physical_sha256']),start)]:
            require(identity.setdefault(left,right)==right, 'inconsistent scene, start or semantics')
    for (layer,start),goals in groups.items():
        require(goals==(['ar-br'] if layer=='shared' else list(BRANCHES)), 'incomplete or misordered assignments')
        if layer=='shared':
            require(('low',start) in groups,'unmatched common receiver start')


def goals(entries):
    return {base.canonical(sorted(d['task']['predicates'])) for d in entries}


def counts(entries):
    tasks = [d['task'] for d in entries]
    return dict(requests=len(tasks),workspaces=len({m['arena'] for m in tasks}),
                graphs=len({m['scene_id'] for m in tasks}),starts=len({m['start_id'] for m in tasks}),
                object_pairs=len({tuple(d['objects'][:2]) for d in entries}),
                graph_assignments=len({m['scene_task_id'] for m in tasks}),semantics=len(goals(entries)))


def summary(entries,part):
    validate(entries)
    layers = {k:[d for d in entries if d['layer']==k] for k in LAYERS}
    names = sorted({d['task']['arena'] for d in entries})
    surfaces = {k:[d for d in entries if d['task']['arena']==k] for k in names}
    starts = Counter(d['task']['start_id'] for d in entries)
    common = {a+'+'+b:len(goals(layers[a]) & goals(layers[b])) for a,b in combinations(LAYERS,2)}
    repetitions = Counter(m['task']['semantic_id'] for m in entries)
    return dict(schema=SCHEMA,part=part,sources=PIN,records=base.sha(base.canonical(entries)),
                total=counts(entries),by_layer={k:counts(v) for k,v in layers.items()},
                by_workspace={k:counts(v) for k,v in surfaces.items()},common_semantics=common,
                requests_per_start={str(k):v for k,v in sorted(Counter(starts.values()).items())},
                requests_per_semantic={str(k):v for k,v in sorted(Counter(repetitions.values()).items())},
                controller_witness_only=True,new_policy_calls=0,new_physical_episodes=0)


def build(part):
    require(part in ('pilot','full'), 'unknown scope')
    if part=='full':
        catalog('pilot')
    by_layer = sources()
    cases = [compile_entry(k,x) for k in LAYERS for x in choose(k,by_layer[k],part=='pilot')]
    card = summary([d for d,_ in cases],part)
    return card,cases


def catalog(part='full'):
    """Return (card, [(evaluator_record, bddl_text), ...]) in registered source order."""
    card,cases = build(part)
    require((ROOT/(part+'.json')).read_bytes().replace(b'\r\n',b'\n')==canonical(card),'catalog drift')
    return card,cases


def files(card,cases):
    index = []
    for i,(record,text) in enumerate(cases):
        task = record['task']
        folder = f'{i:04d}'
        yield folder+'/episode.bddl',text.encode()
        yield folder+'/request.json',canonical(record)
        index.append(dict(path=folder,layer=record['layer'],request=task['request_id'],start=task['start_id'],
                          semantic=task['semantic_id'],bddl=task['bddl_sha256'],witness=record['evidence']['witness']))
    yield 'index.json',canonical(dict(card=card,entries=index))


def export(folder,part='full'):
    card,cases = catalog(part)
    folder.mkdir(parents=True,exist_ok=False)
    for name,data in files(card,cases):
        dest = folder/name
        dest.parent.mkdir(exist_ok=True)
        with dest.open('xb') as f:
            f.write(data)
    return verify(folder,part)


def verify(folder,part='full'):
    card,cases = catalog(part)
    require(folder.is_dir() and not folder.is_symlink(), 'missing or linked export')
    expected = set()
    for name,data in files(card,cases):
        path = folder/name
        require(not path.parent.is_symlink() and not path.is_symlink() and path.is_file() and path.read_bytes()==data,
                'changed or missing export: '+name)
        expected.add(path)
        if path.parent!=folder:
            expected.add(path.parent)
    require(set(folder.rglob('*'))==expected,'unexpected files in output')
    return card


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--part',choices=('pilot','full'),default='full')
    op = ap.add_mutually_exclusive_group()
    op.add_argument('--out',type=Path,help='new evaluator folder, never overwritten')
    op.add_argument('--check',type=Path,help='verify all exported bytes and the exact file list')
    args = ap.parse_args()
    if args.out:
        result = export(args.out,args.part)
    elif args.check:
        result = verify(args.check,args.part)
    else:
        result = catalog(args.part)[0]
    print(json.dumps(result,indent=2,sort_keys=True))
