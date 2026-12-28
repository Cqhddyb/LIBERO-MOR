"""Audit destination triplets and export their admission kit. No simulator or dependencies."""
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
import vla_diag_destination_triplets as api
import vla_diag_atlas_native_kit as kit
import independent222 as pack
import independent242 as second
from vla_diag_destination_triplets import inputs, digest, need, GOALS
from independent222 import read, pin

LOW = dict(molmo='codex-190-atlas-low-policy-panel',tbd='codex-191-atlas-low-second-policy')
LOW_PINS = dict(molmo='7fffe59554b9319d30d2402a66a714b6ae1bba03c775a741b6988ea1fc486505',
                tbd='4d6c0dc8fc0bdea850843919683faed45ee0bf4d4a99f284e0bfdd9f8dc369c0')
PAIR = '8cd4f206c9780bd0374d0ae9a9d53083e864845d7b415f4f27641d24c017a257'
PREVIOUS = 'a214d9c5ae1ff10519a9673b3e01998e5c733e87719a884a09604b8823936b35'
CAT = kit.CAT


def jobs(part):
    need(part in ('pilot','full'),'unknown part')
    if part=='full':
        need((HERE/'pilot.json').is_file(), 'verify pilot first')
    selected = [j for j in pack.roster()['jobs'] if j['prior_start'] is not None]
    need(len(selected)==len({j['proof']['start'] for j in selected})==32 and
         [j['index'] for j in selected[:2]]==[0,1], 'different overlap')
    return selected[:2] if part=='pilot' else selected


@lru_cache(None)
def references():
    old,files = kit.published('full')
    need(old['index_sha256']==PREVIOUS,'different split kit')
    old_docs = {v['request']:inputs.load(files[v['path']+'/request.json'])
                for v in inputs.load(files['index.json'])['entries']}
    bank = {(rec['task']['start_id'],rec['task']['goal']):(rec,text)
            for rec,text in CAT.catalog()[1] if rec['layer'] in ('low','shared')}
    need(len(bank)==164+74,'duplicate key')
    return old_docs,bank


def cases(part):
    previous,bank = references()
    out = []
    for job in jobs(part):
        proof = job['proof']
        for goal in GOALS:
            r,text = bank[proof['start'],goal]
            m = r['task']
            expected = dict(bddl=m['bddl_sha256'],**{k:proof[k] for k in ('seed','trace','end','rgb')})
            need(m['scene_id']==proof['scene'] and proof['seed']==m['seed'] and
                 all(proof[k]==r['evidence'][k] for k in ('trace','end')), 'different physical origin')
            if goal==GOALS[-1]:
                need(r['layer']=='shared' and job['request']==m['request_id'] and job['witness']==r['evidence']['witness']
                     and job['semantic']==m['semantic_id'] and job['bddl']==expected['bddl'], 'different shared task')
            else:
                need(r['layer']=='low' and previous[m['request_id']]==dict(r,expected=expected,control_source='189'),
                     'different split task or witness')
            out.append((dict(r,expected=expected),text))
    CAT.validate([r for r,_ in out])
    return out


def bundle(part):
    caseset = cases(part)
    code = SCRIPTS/'vla_diag_destination_triplets.py'
    files = {'kit/verify_native.py':Path(inputs.__file__).read_bytes().replace(b'\r\n',b'\n'),
             code.name:code.read_bytes().replace(b'\r\n',b'\n')}
    index = []
    for i,(r,text) in enumerate(caseset):
        folder = f'{i:04d}'
        raw = CAT.canonical(r)
        files['kit/'+folder+'/episode.bddl'] = text.encode()
        files['kit/'+folder+'/request.json'] = raw
        index.append(dict(path=folder,request=r['task']['request_id'],record=digest(raw)))
    meta = dict(schema=inputs.VERSION,part=part,entries=index,counts=CAT.counts([r for r,_ in caseset]),
                split_index=PREVIOUS,shared=pack.PIN,reset_ticks=30,hz=20,budget=560,
                diagnostic=digest(files[code.name]),verifier=digest(files['kit/verify_native.py']))
    files['kit/index.json'] = CAT.canonical(meta)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer,'w') as z:
        for name in sorted(files):
            x = zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            x.create_system = 3
            x.external_attr = 0o100644<<16
            z.writestr(x,files[name])
    data = buffer.getvalue()
    with zipfile.ZipFile(BytesIO(data)) as z:
        need(z.testzip() is None and z.namelist()==sorted(files) and all(z.read(k)==v for k,v in files.items()),'bad zip')
    return dict(index=digest(files['kit/index.json']),zip_sha256=digest(data),files=len(files),bytes=len(data),
                counts=meta['counts']),data


def normalized(physical,objects):
    s = physical['streams']
    out = {}
    for i,obj in enumerate('ab'):
        fingers = s['fingers'][objects[i]+'_1']
        for atom in (obj+'p',obj+'r'):
            out[atom] = ''.join(str(int(code)+4*(f!='0')) for code,f in zip(s['atoms'][atom],fingers,strict=True))
    return out


def sources(name):
    low = HERE.parent/LOW[name]
    plan = read(low/'plan.json')
    card = read(low/'card.json')
    active = pack.roster()
    config = active['profiles'][name]
    need(pin(card)==LOW_PINS[name] and pin(plan)==config['prior']==card['plan'] and
         all(plan[k]==config[k] for k in ('profile','horizon','identity')) and plan['goals'][4:]==list(GOALS[:2]),
         'incorrect native sources')
    pair = read(pack.HERE/'paired.json')
    new = read(pack.HERE/f'card_{name}.json')
    need(pin(pair)==PAIR and pin(new)==pair['bindings'][list(LOW).index(name)] and
         new['roster']==pack.PIN and new['verified']==74,'unconfirmed packing receipts')
    return low,plan,card,active,new


def raw_rows(name,part):
    low,plan,card,active,new = sources(name)
    eligible = jobs(part)
    indices = [r['index'] for r in active['jobs'] if r['index'] not in active['pilot']]
    @lru_cache(None)
    def load(shared,shard):
        suffix = 'pilot.json' if shard<0 else f'shard{shard}.json.gz'
        file = pack.HERE/(name+'-'+suffix) if shared else low/suffix
        data = read(file)
        need(pin(data)==(new if shared else card)['bindings'][str(shard)],'changed receipt shard')
        return data
    for j in eligible:
        q,i = j['prior_start'],j['index']
        proof = j['proof']
        need(plan['starts'][q]==proof,'reset proof changed')
        split = {}
        for u,goal in enumerate(GOALS[:2],4):
            s,pos = (-1,0) if q==0 else ((q-1)%6,(q-1)//6)
            d = load(False,s)[6*pos+u]
            ticket = dict(slot=6*q+u,key=plan['keys'][6*q+u],roster=pin(plan),profile=plan['profile'],proof=pin(proof))
            r = d['result']
            need(d['exclusive_at_end'] is True and pin(d['ticket'])==pin(ticket) and r['key']==ticket['key']
                 and r['goal']==goal and r['condition']=='clean' and pin(r['physical'])==r['replay'],'split ticket')
            split[goal] = r['physical']
        s,pos = (-1,active['pilot'].index(i)) if i in active['pilot'] else (indices.index(i)%6,indices.index(i)//6)
        row = load(True,s)[pos]
        pack.receipt(active,name,i,row)
        yield proof,split,row['physical']


def measured(name,part,roster):
    ledger,direct,bindings = [],{},[]
    ids = {(r['task']['start_id'],r['task']['goal']):k for k,r in roster.items()}
    for proof,split,shared in raw_rows(name,part):
        start = proof['start']
        for goal in GOALS:
            key = ids[start,goal]
            r = roster[key]
            physical = shared if goal==GOALS[-1] else split[goal]
            atoms = normalized(physical,r['objects']) if goal==GOALS[-1] else physical['dual']['atoms']
            observed = dict(bddl=r['task']['bddl_sha256'],**{k:proof[k] for k in ('seed','trace','end','rgb')})
            ledger.append(dict(request=key,actual=observed,atoms=atoms))
            bindings.append([key,pin(physical)])
        direct[start] = second.recount(split,shared,r['objects'])
    events = api.evaluate(roster,ledger)
    need(pin(events['events'])==pin(direct),'two paths disagree')
    second.verify_counts(events['summary'],direct)
    return ledger,dict(receipts=pin(bindings),events=pin(direct),**events['summary']),direct


def audit(part):
    if part=='full':
        need(pin(audit('pilot'))==pin(read(HERE/'pilot.json')),'changed pilot')
    info,_ = bundle(part)
    roster = {r['task']['request_id']:r for r,_ in cases(part)}
    stats,events = {},{}
    for name in LOW:
        _,stats[name],events[name] = measured(name,part,roster)
    left,right = events.values()
    need(left.keys()==right.keys() and len(left)*3==len(roster),'panels incomplete')
    cells = Counter((left[k][o]['change']=='follows',right[k][o]['change']=='follows') for k in left for o in 'ab')
    pair = dict(both=cells[1,1],molmo_only=cells[1,0],tbd_only=cells[0,1],neither=cells[0,0])
    return dict(schema='atlas-destination-triplets-v1',part=part,kit=info,split_cards=LOW_PINS,shared_pair=PAIR,
                policies=stats,paired_follows=pair,new_trials=0)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('part',choices=('pilot','full'))
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--out',type=Path)
    args = ap.parse_args()
    data = audit(args.part)
    path = HERE/(args.part+'.json')
    if args.write:
        with path.open('xb') as f:
            f.write(CAT.canonical(data))
    need(pin(read(path))==pin(data),'different audit')
    if args.out:
        meta,z = bundle(args.part)
        need(meta==data['kit'],'kit drift')
        with args.out.open('xb') as f:
            f.write(z)
    print(pin(data),data['kit'],data['paired_follows'])
