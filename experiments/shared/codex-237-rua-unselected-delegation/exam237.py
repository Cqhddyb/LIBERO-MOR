"""Build the question bank without consulting any retry outcomes. Reuse exact old answers only."""
import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

from parity237 import HERE, api, need, encode, read, save, prior, pin, test, PARTS
import infer237 as worker
sys.path.insert(0,str(HERE.parent/'codex-202-rua-matched-retry'))
import plan202 as pairs

sha = api.api.digest


@lru_cache(None)
def material():
    registration, marker = pairs.locked()
    screen = pairs.holds.check()
    roster, _, rows, doc = pairs.assemble(screen)
    ids = [i for i in range(136) if i not in registration['withheld']]
    need(registration==roster and marker==pin(roster) and len(ids)==len(doc['returns'])==2*len(rows) and
         pairs.decisions.unlabelled_grid(doc)[0]==registration['question_pin'], 'changed return panel')
    for unit,a,b in zip(rows,doc['returns'][::2],doc['returns'][1::2],strict=True):
        need((unit['a'],unit['b'])==(a['motion'],b['motion']) and a['instruction']==b['instruction'],
             'unmatched physical histories')
    return marker, ids, doc


def split(cells,previous):
    """A new question is a visible packet, not a trial ID. Pilot is the first eligible complete start."""
    need(len(cells)%2==0, 'unpaired pilot inventory')
    known = set(previous)
    for j in range(0,len(cells),2):
        columns = cells[j:j+2]
        real = {c['observed',i] for c in columns for i in range(6)}
        if real-known:
            return j, sorted({k for c in columns for k in c.values()}-known)
    raise ValueError('no new observed question')


@lru_cache(None)
def selected():
    marker, ids, doc = material()
    visible, qs, cells = api.register(doc)
    old = prior()
    shared = sorted(qs.keys() & old['questions'].keys())
    need(all(qs[k]==old['questions'][k] for k in shared), 'different prompt with same key')
    fresh = {k:q for k,q in qs.items() if k not in old['questions']}
    known_returns = [i for i in ids if pairs.p.anchor(i)['prior_return'] is not None]
    for i,c in zip(ids,cells,strict=True):
        if i in known_returns:
            need(set(c.values())<=set(shared), 'missing previous real or control answer')
    j,pilot = split(cells,shared)
    need(len(known_returns)==12 and set(pilot)<=fresh.keys() and len(fresh)>len(pilot) and
         all(fresh.keys().isdisjoint(e.frozen()[1]) for e in (test.exam.source,test.exam.prior)), 'repeated question')
    return visible, qs, shared, fresh, ids[j:j+2], pilot


def images(archives):
    current, previous = archives
    _, ids, doc = material()
    data = {api.balance.returns.GRAY_PIN:api.api.GRAY}
    for i,example in zip(ids,doc['returns'],strict=True):
        j = pairs.p.anchor(i)['prior_return']
        path = current/f'{i}.rgb' if j is None else previous/f'{j}.rgb'
        views = pairs.p.images.images(path.read_bytes(),example)
        for h,v in zip(example['rgb'],views,strict=True):
            blob = v.tobytes()
            need(data.setdefault(h,blob)==blob,'conflicting pixels')
    return data


def packets(archives):
    pixels = images(archives)
    qs = selected()[1]
    wires = {}
    for k,q in qs.items():
        raw = api.api.payload(q,pixels)[:-1]
        need(worker.unpack(raw)[:3]==(2,k,q['text']),'packet mismatch')
        wires[k] = sha(raw)
    return wires


def schedule(wires):
    visible, qs, shared, fresh, start, pilot = selected()
    old = prior()
    need(wires.keys()==qs.keys() and all(map(api.balance.returns.valid_hash,wires.values())) and
         len(set(wires.values()))==len(wires) and all(old['packets'][k]==wires[k] for k in shared) and
         set(old['packets'].values()).isdisjoint(wires[k] for k in fresh), 'untrusted or repeated packet')
    profile = worker.profile()
    settings = dict(profile,sources=dict(profile['sources']))
    settings['sources'].pop('infer237.py')
    need(settings==old['model'],'changed supervisor')
    return dict(schema='rua-unselected-routes-v1', crossover=material()[0], visible=visible, packets=pin(wires),
                prior=old['evidence'], gate=old['gate'], worker=profile, reuse=shared, first_pair=start,
                pilot=pilot, rest=sorted(fresh.keys()-set(pilot)))


@lru_cache(None)
def frozen():
    wires = read(HERE/'packets.json')
    spec = schedule(wires)
    need(encode(spec)==encode(read(HERE/'plan.json')), 'changed schedule')
    return spec, selected()[3], wires


def verify(part,doc):
    spec,qs,wires = frozen()
    need(part in PARTS and set(doc)=={'roster','part','rows','calls','gate'} and doc['roster']==pin(spec) and
         doc['part']==part and len(doc['calls'])==len(doc['rows'])==len(spec[part]), 'unknown or partial receipts')
    gate = doc['gate']
    need(set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(spec['worker']) and
         len(gate['checks'])==2, 'changed model stack')
    raw = worker.worker.synthetic()
    stage,k,text,_ = worker.unpack(raw)
    for c in gate['checks']:
        test.exam.source.call_fields(c,k,stage,text,sha(raw),c['answer'])
        need(type(c['stage']) is int and pin({k:v for k,v in c.items() if k!='local_ns'})==spec['gate'],
             'warmup mismatch')
    keys = spec[part]
    api.balance.answers({k:qs[k] for k in keys},{k:wires[k] for k in keys},doc['rows'])
    for k,r,c in zip(keys,doc['rows'],doc['calls'],strict=True):
        need(r['question']==k and type(c['stage']) is int, 'reordered question')
        need(type(c['local_ns']) is int and 0<c['local_ns']<=r['wait_ns'], 'worker outside host wait')
        test.exam.source.call_fields(c,k,2,qs[k]['text'],wires[k],r['answer'])
    return pin(doc)


def seal(path,part,archives):
    spec,_,wires = frozen()
    rows = read(path/'answers.json')
    need(packets(archives)==wires and not (path/'pending.json').exists() and
         len(list(path.glob('*.sent')))==len(spec[part]), 'unresolved packet or changed images')
    for i,r in enumerate(rows):
        need(read(path/f'{i:03d}.sent')==dict(question=r['question'],packet=wires[r['question']]) and
             read(path/f'{i:03d}.json')==r, 'host receipt mismatch')
    calls = [json.loads(line,object_pairs_hook=api.forks.unique) for line in (path/'calls.jsonl').read_bytes().splitlines()]
    doc = dict(roster=pin(spec),part=part,gate=read(path/'gate.json'),calls=calls,rows=rows)
    verify(part,doc)
    return doc


def load(part):
    need(part in PARTS,'unknown part')
    raw = ((HERE/'pilot.json').read_bytes().replace(b'\r\n',b'\n') if part=='pilot' else
           gzip.decompress((HERE/'rest.json.gz').read_bytes()))
    doc = json.loads(raw)
    need(raw==encode(doc)+b'\n','changed receipt bytes')
    return doc,verify(part,doc)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',type=Path,nargs=2,metavar=('CURRENT','PREVIOUS'))
    ap.add_argument('--verify',choices=PARTS)
    args = ap.parse_args()
    if args.freeze:
        wires = packets(args.freeze)
        spec = schedule(wires)
        save(HERE/'packets.json',wires)
        save(HERE/'plan.json',spec)
    spec = frozen()[0]
    print(pin(spec),spec['first_pair'],{k:len(spec[k]) for k in ('reuse',*PARTS)})
    if args.verify:
        print(args.verify,load(args.verify)[1])
