"""Independent selection, BDDL parsing and per-policy admission replay; standard library only."""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import verify_native as gate
from verify_native import digest, encode, load, need

sys.path.insert(0,str(HERE.parent/'codex-231-atlas-joint-catalog'))
import audit231


def read(path):
    return load(gzip.decompress(path.read_bytes()) if path.suffix=='.gz' else path.read_bytes())


def sources(part):
    prior = HERE.parent/'codex-233-atlas-native-joint-coverage'
    data = read(prior/'native.json.gz')['panels']
    panels = {model:{r['request']:r for group in ('low','next','first') for r in entries[group]['rows']}
              for model,entries in data.items()}
    known = set(panels['molmo'])
    need(len(known)==410 and known==panels['tbd'].keys(), 'different complete native panels')
    old = read(audit231.HERE/'sources.json.gz')['panels']
    fresh = HERE.parent/'codex-234-atlas-native-reset-witness'
    jobs = read(fresh/'plan.json')['jobs']
    receipts = read(fresh/'pilot.json')
    for i in range(1,5):
        receipts += read(fresh/f'shard{i}.json.gz')
    new = {r['ticket']['key']:r for r in receipts}
    need(len(new)==len(receipts)==len(jobs)==330, 'changed physical controls')
    jobs = {j['request']:(i,j) for i,j in enumerate(jobs)}
    selected, first = {}, {}
    for ref in old['original']+old['low']:
        k = ref['request']
        if k not in known:
            continue
        arena = ref['scene'].split('--')[0]
        first.setdefault(arena,ref['start'])
        if part=='pilot' and ref['start']!=first[arena]:
            continue
        if arena in audit231.ROOMS:
            i,j = jobs[k]
            r = new[j['key']]
            need(j['old']==ref['witness'] and r['ticket']['slot']==i and
                 r['replay']==digest(encode(r['physical'])) and r['physical']['strict'] and
                 all(ref[f]!=r[f]==j[f] for f in ('trace','end')), 'not an exact replacement')
            ref = dict(ref,trace=r['trace'],end=r['end'],witness=j['key'],index=i,replay=r['replay'])
        else:
            need(k not in jobs,'low control replaced')
        selected[k] = ref
    need(len(selected)==(12 if part=='pilot' else 410),'bad schedule')
    return selected,panels


def audit(part,folder):
    doc = read(HERE/(part+'.json'))
    checks = gate.verify(folder,doc['index_sha256'])
    selected,panels = sources(part)
    need(list(checks)==list(selected),'different roster')
    units = []
    for i,(key,r) in enumerate(checks.items()):
        text = (folder/f'{i:04d}/episode.bddl').read_bytes().decode()
        units.append(audit231.inspect(r,text,selected[key]))
    counted = dict(requests=len(units),starts=len({s for _,_,_,s in units}),
                   workspaces=len({room for room,_,_,_ in units}),graphs=len({(room,o) for room,o,_,_ in units}),
                   semantics=len({g for _,_,g,_ in units}),object_pairs=len({o[:2] for _,o,_,_ in units}),
                   graph_assignments=len({(room,o,g) for room,o,g,_ in units}))
    need(counted==doc['counts'] and set(Counter(s for _,_,_,s in units).values())=={2},'counts or pair mismatch')
    validated = {}
    for name,ledger in panels.items():
        observations = []
        for k in reversed(selected):
            row = ledger[k]
            fields = {key:row[key] for key in ('bddl','seed','trace','end','rgb')}
            observations.append(dict(request=k,actual=fields))
            need(checks[k]['task']['semantic_id']==row['semantic'] and checks[k]['task']['start_id']==row['start'],
                 'wrong native task')
        validated[name] = gate.check_ledger(checks,observations)
    return dict(index=doc['index_sha256'],verified=validated,counts=counted)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('part',choices=('pilot','full'))
    p.add_argument('folder',type=Path)
    print(encode(audit(**vars(p.parse_args()))).decode())
