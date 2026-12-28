"""Append completed same-receiver records to the sealed split kit. Never rewrite an old result."""
import argparse
from collections import Counter
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(HERE),str(SCRIPTS),str(HERE.parent/'codex-222-atlas-pack-policies')]
import vla_diag_atlas_joint_breadth as scoring
from vla_diag_atlas_joint_breadth import gate, digest, need
import vla_diag_atlas_native_kit as kit
from vla_diag_atlas_native_kit import CAT, native
import independent222 as pack
from independent222 import pin,read
import independent244 as other

ORIGINAL = 'a214d9c5ae1ff10519a9673b3e01998e5c733e87719a884a09604b8823936b35'
PILOT = '4d9f7b34aef4aaa3ca81898fe29245f6f4458b402f61a39b50e492aa7424c672'
PAIR = '8cd4f206c9780bd0374d0ae9a9d53083e864845d7b415f4f27641d24c017a257'


@lru_cache(None)
def selected(part):
    need(part in ('pilot','full'),'unknown part')
    complete = kit.published('full')
    need(complete[0]['index_sha256']==ORIGINAL and pack.compare()==PAIR,'unconfirmed inputs')
    doc,files = kit.published('pilot') if part=='pilot' else complete
    need(doc['index_sha256']==(PILOT if part=='pilot' else ORIGINAL), 'split roster drift')
    result = []
    for key in gate.load(files['index.json'])['entries']:
        folder = key['path']+'/'
        result.append((gate.load(files[folder+'request.json']),files[folder+'episode.bddl']))
    # The complete catalog checks both low assignments for each shared task, including
    # those with no policy evidence. Do not promote the missing assignments into this kit.
    shared = {r['task']['request_id']:(r,text.encode()) for r,text in CAT.catalog()[1] if r['layer']=='shared'}
    plan = pack.roster()
    need(len(shared)==len(plan['jobs'])==74 and plan['pilot']==[0,17],'packing sources changed')
    for job in plan['jobs']:
        if part=='pilot' and job['index'] not in plan['pilot']:
            continue
        item,raw = shared[job['request']]
        m,proof = item['task'],job['proof']
        need(job['bddl']==digest(raw)==m['bddl_sha256'] and job['semantic']==m['semantic_id'] and
             job['witness']==item['evidence']['witness'] and proof['start']==m['start_id'] and
             proof['scene']==m['scene_id'] and proof['seed']==m['seed'] and
             all(proof[k]==item['evidence'][k] for k in ('trace','end')), 'different packing witness')
        expected = dict(bddl=job['bddl'],**{k:proof[k] for k in ('seed','trace','end','rgb')})
        result.append((dict(item,expected=expected,control_source='221'),raw))
    seen,starts,witnesses = set(),{},set()
    for rec,raw in result:
        m,v = rec['task'],rec['expected']
        sig = pin([m['arena'],m['scene_id'],m['physical_sha256'],rec['objects'],v['seed'],v['trace'],v['end'],v['rgb']])
        need(m['request_id'] not in seen and m['bddl_sha256']==digest(raw)==v['bddl'] and
             rec['evidence']['witness'] not in witnesses and starts.setdefault(m['start_id'],sig)==sig,
             'different start, duplicate request or repeated control')
        seen.add(m['request_id'])
        witnesses.add(rec['evidence']['witness'])
    need(len(seen)==(14 if part=='pilot' else 484),'incomplete union')
    return result


def bundle(cases,part):
    scorer = Path(scoring.__file__)
    files = {scorer.name:scorer.read_bytes().replace(b'\r\n',b'\n'),
             'kit/verify_native.py':Path(gate.__file__).read_bytes().replace(b'\r\n',b'\n')}
    entries = []
    for i,(r,bddl) in enumerate(cases):
        path = f'{i:04d}'
        raw = CAT.canonical(r)
        files['kit/'+path+'/request.json'] = raw
        files['kit/'+path+'/episode.bddl'] = bddl
        entries.append(dict(path=path,request=r['task']['request_id'],record=digest(raw)))
    records = [r for r,_ in cases]
    counts = CAT.counts(records)
    index = dict(schema=gate.VERSION,part=part,entries=entries,counts=counts,reset_ticks=30,budget=560,hz=20,
                 split_index=ORIGINAL if part=='full' else PILOT,shared=pack.PIN,catalog=CAT.PIN,
                 verifier=digest(files['kit/verify_native.py']),scorer=digest(files[scorer.name]))
    files['kit/index.json'] = CAT.canonical(index)
    stream = BytesIO()
    with zipfile.ZipFile(stream,'w') as output:
        for filename in sorted(files):
            item = zipfile.ZipInfo(filename,(1980,1,1,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644<<16
            output.writestr(item,files[filename])
    raw = stream.getvalue()
    with zipfile.ZipFile(BytesIO(raw)) as check:
        need(check.testzip() is None and check.namelist()==sorted(files) and
             all(check.read(k)==v for k,v in files.items()), 'bad archive')
    freq = Counter(r['task']['start_id'] for r in records)
    return dict(index=digest(files['kit/index.json']),zip_sha256=digest(raw),files=len(files),bytes=len(raw),
                counts=counts,requests_per_start=Counter(str(n) for n in freq.values()),
                controls=Counter(r['control_source'] for r in records)),raw


def shared_rows(name,part):
    plan = pack.roster()
    ids = [j['index'] for j in plan['jobs'] if j['index'] not in plan['pilot']]
    out = {}
    card = read(pack.HERE/f'card_{name}.json')
    for n in range(-1,0 if part=='pilot' else 6):
        suffix = 'pilot.json' if n==-1 else f'shard{n}.json.gz'
        block = read(pack.HERE/(name+'-'+suffix))
        need(pin(block)==card['bindings'][str(n)],'different packing receipts')
        for i,r in zip(plan['pilot'] if n==-1 else ids[n::6],block,strict=True):
            need(i not in out,'duplicate packing receipt')
            out[i] = r,pack.receipt(plan,name,i,r)
    return out


def measured(cases,part,name):
    data = native.source()
    plan = pack.roster()
    need(data['profiles']==plan['profiles'],'changed model')
    prior = native.select(data,'full')[name]
    jobs = {j['request']:j for j in plan['jobs']}
    receipts = shared_rows(name,part)
    events,sources = {},{}
    archived = 0
    for record,_ in cases:
        key = record['task']['request_id']
        group,ref = prior[key]
        checked = native.bind(record,group,ref,data['profiles'][name])
        need(gate.admit(record,kit.measured(ref))==record['task']['instruction'],'different camera or goal')
        if group=='shared':
            j = jobs[key]
            raw,details = receipts.pop(j['index'])
            need(j['keys'][name]==ref['key']==raw['ticket']['key'] and ref['index']==j['index'], 'wrong skill')
            evidence = dict(raw=pin(raw),replay=raw['replay'])
            if ref['receipt'] is not None:
                need(ref['receipt']==evidence,'old receipt overwritten')
                archived+=1
            streams = raw['physical']['streams']
            first,last = [],[]
            for k,obj in zip(('ar','br'),record['objects'][:2],strict=True):
                local = ''.join('+' if a=='3' and b=='0' else '-' for a,b in
                                zip(streams['atoms'][k],streams['fingers'][obj+'_1'],strict=True))
                first.append(local.find('+'*10)+10 if '+'*10 in local else None)
                last.append(local.endswith('+'*10))
            flags = details['flags']
            need(sum(last)==details['targets'],'wrong shared components')
        else:
            need(checked['status']=='complete_panel','incomplete split')
            first,last,flags = ref['first'],ref['last'],checked['events']
            evidence = {k:checked[k] for k in ('raw','replay')}
        events[key] = scoring.event(record,flags['strict'],flags['tolerant'],first,last)
        sources[key] = evidence
    need(not receipts and len(events)==len(cases) and archived==(2 if part=='pilot' or name=='molmo' else 14),
         'missing, unmatched, or duplicated original')
    return events,dict(sources=pin(sources),events=pin(events),prior_shared=archived,coverage=scoring.summary(events))


def audit(part):
    if part=='full':
        need(pin(audit('pilot')[0])==pin(read(HERE/'pilot.json')),'different pilot')
    cases = selected(part)
    info,raw = bundle(cases,part)
    results,policies = {},{}
    for name in ('molmo','tbd'):
        results[name],policies[name] = measured(cases,part,name)
    left,right = results.values()
    need(left.keys()==right.keys(),'different requests')
    paired = {metric:pack.paired((left[k][metric],right[k][metric]) for k in left) for metric in scoring.METRICS}
    report = dict(schema='atlas-244-joint-breadth-v1',part=part,kit=info,split=ORIGINAL,shared=PAIR,
                  policies=policies,paired=paired,whole_catalog_score=None,new_trials=0)
    other.verify(report,raw,results)
    return report,raw


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('part',choices=('pilot','full'))
    p.add_argument('--write',action='store_true')
    p.add_argument('--out',type=Path)
    args = p.parse_args()
    card,archive = audit(args.part)
    path = HERE/(args.part+'.json')
    if args.write:
        with path.open('xb') as f:
            f.write(CAT.canonical(card))
    need(pin(read(path))==pin(card),'changed summary')
    if args.out:
        with args.out.open('xb') as f:
            f.write(archive)
    print(args.part,pin(card),card['kit'],card['paired'])
