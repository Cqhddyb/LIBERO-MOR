"""Rebuild the Atlas Native matched-start kit without a simulator, model or image archive."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_atlas_joint_coverage as native
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_atlas_joint_coverage as native

HERE = native.HERE.parent/'codex-236-atlas-native-start-kit'
CONTROL = HERE.parent/'codex-234-atlas-native-reset-witness'
sys.path[:0] = [str(HERE),str(CONTROL)]
import verify_native as gate
import independent234 as independent

CAT = native.catalog
SNAPSHOT = 'e3e06514026128dcff7c9562e021b1d6b156e3cc63b150c4282c0fbc48ad9081'
CONTROLS = 'f7ed0ec0fd5be87855bb1bb32581738e2ef631096896f86d74ac59837c7a2f2f'
need = gate.need


def new_evidence():
    check = independent.audit()
    result = json.loads((CONTROL/'card.json').read_bytes())
    need(native.digest(result)==CONTROLS and result['parent']==SNAPSHOT and result['plan']==check['plan']
         and result['batches']==check['batches'] and check['verified']==330 and
         check['summary']['unconfirmed']==[] and check['summary']['exact_of_410']==410, 'unconfirmed new controls')
    plan = json.loads((CONTROL/'plan.json').read_bytes())
    need(native.digest(plan)==check['plan'],'control roster drift')
    proofs = {}
    for n,pin in enumerate(check['batches']):
        raw = (gzip.decompress((CONTROL/f'shard{n}.json.gz').read_bytes()) if n else
               (CONTROL/'pilot.json').read_bytes())
        rows = json.loads(raw)
        need(native.digest(rows)==pin, 'different receipt batch')
        for r in rows:
            i = r['ticket']['slot']
            j = plan['jobs'][i]
            need(j['request'] not in proofs and independent.independently(j,i,r),'duplicate or unmatched witness')
            proofs[j['request']] = dict(index=i,witness=j['key'],trace=j['trace'],end=j['end'],replay=r['replay'])
    need(len(proofs)==330, 'missing controls')
    return proofs


def measured(row):
    return {k:row[k] for k in ('bddl','seed','trace','end','rgb')}


def selected(part):
    need(part in ('pilot','full'), 'unknown kit scope')
    prior, ledger = native.published('full')
    need(native.digest(prior)==SNAPSHOT and prior['exact_witness_score'] is None, 'different parent audit')
    fresh = new_evidence()
    entries = CAT.catalog()[1]
    data = native.source()
    sources = native.select(data,'full')
    cases, first, seen = [], {}, set()
    for r,(entry,bddl) in zip(ledger,entries,strict=True):
        if r['group'] not in ('first','next','low'):
            continue
        task = entry['task']
        request = task['request_id']
        first.setdefault(task['arena'],task['start_id'])
        need(request==r['request'] and request not in seen, 'wrong catalog order')
        seen.add(request)
        if part=='pilot' and task['start_id']!=first[task['arena']]:
            continue
        if entry['layer']=='original':
            proof = fresh[request]
            need(all(proof[k]!=entry['evidence'][k] for k in ('trace','end','witness')), 'old control reused')
        else:
            need(entry['layer']=='low' and request not in fresh, 'not a split-goal start')
            proof = entry['evidence']
        record = dict(entry,evidence=proof)
        views = []
        for p in native.POLICIES:
            group, origin = sources[p][request]
            checked = native.bind(record,group,origin,data['profiles'][p])  # strict by default
            need(group==r['group'] and checked['status']=='complete_panel','partial evidence')
            views.append(measured(origin))
        need(gate.encode(views[0])==gate.encode(views[1]) and
             native.digest({k:views[0][k] for k in ('trace','end','rgb')})==r['native_input'],'different views')
        record.update(expected=views[0],control_source='234' if request in fresh else '189')
        cases.append((record,bddl))
    docs = [rec for rec,_ in cases]
    CAT.validate(docs)
    need(len(first)==6 and len(seen)==410 and set(fresh)<=seen and len(cases)==(12 if part=='pilot' else 410),
         'unexpected roster')
    for a,b in zip(docs[::2],docs[1::2],strict=True):
        need(a['task']['start_id']==b['task']['start_id'] and a['expected']['bddl']!=b['expected']['bddl'] and
             all(a['expected'][k]==b['expected'][k] for k in ('seed','trace','end','rgb')),'unmatched assignments')
    return cases


def compile_kit(part):
    if part=='full':
        published('pilot')
    cases = selected(part)
    docs = [r for r,_ in cases]
    code = (HERE/'verify_native.py').read_bytes().replace(b'\r\n',b'\n')
    payload = {'verify_native.py':code}
    items = []
    for i,(record,text) in enumerate(cases):
        folder = f'{i:04d}'
        raw = CAT.canonical(record)
        payload[folder+'/request.json'] = raw
        payload[folder+'/episode.bddl'] = text.encode()
        items.append(dict(path=folder,request=record['task']['request_id'],record=gate.digest(raw)))
    counts = CAT.counts(docs)
    sources = Counter(d['control_source'] for d in docs)
    workspaces = Counter(d['task']['arena'] for d in docs)
    index = dict(schema=gate.VERSION,part=part,verifier=gate.digest(code),entries=items,counts=counts,
                 sources=sources,workspaces=workspaces,control=CONTROLS,native=SNAPSHOT,catalog=CAT.PIN,
                 reset_ticks=30,budget=560,hz=20)
    payload['index.json'] = CAT.canonical(index)
    summary = dict(index_sha256=gate.digest(payload['index.json']),files=len(payload),
                   **{k:v for k,v in index.items() if k!='entries'},new_episodes=0,score=None)
    return summary,payload


def published(part):
    doc,files = compile_kit(part)
    need(CAT.canonical(doc)==(HERE/f'{part}.json').read_bytes().replace(b'\r\n',b'\n'), 'unpublished kit')
    return doc,files


def export(folder,part):
    doc,payload = published(part)
    folder.mkdir(parents=True,exist_ok=False)
    for name,raw in payload.items():
        path = folder/name
        path.parent.mkdir(exist_ok=True)
        with path.open('xb') as stream:
            stream.write(raw)
    gate.verify(folder,doc['index_sha256'])
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--part',choices=('pilot','full'),default='full')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--out',type=Path,help='new evaluator directory')
    mode.add_argument('--check',type=Path,help='validate an existing export')
    mode.add_argument('--freeze',action='store_true',help='maintainer: record a new summary once')
    args = p.parse_args()
    if args.freeze:
        data = CAT.canonical(compile_kit(args.part)[0])
        with (HERE/f'{args.part}.json').open('xb') as f:
            f.write(data)
    result = export(args.out,args.part) if args.out else published(args.part)[0]
    if args.check:
        gate.verify(args.check,result['index_sha256'])
    print(json.dumps(result,indent=2,sort_keys=True))
