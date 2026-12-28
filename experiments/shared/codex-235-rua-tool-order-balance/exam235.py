"""Commit only the complementary, previously unasked tool menus. No branch outcomes here."""
import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path

import infer235 as endpoint
import exam232 as previous
from exam232 import exam, encode, need, read, save, sha
import vla_diag_rua_tool_orders as api

HERE = Path(__file__).resolve().parent
PARTS = ('pilot','rest')
MODELS = ('2b','8b')


def pin(x):
    return sha(encode(x))


@lru_cache(None)
def selected():
    old = exam.frozen()[1]
    qs, cells = api.grid(exam.examples())
    need(previous.frozen()[1]==old and all(qs[k]==q for k,q in old.items()), 'old questions changed')
    new = {k:q for k,q in qs.items() if k not in old}
    pilot = set(cells[0].values())-old.keys()
    need(len(new)==177 and len(pilot)==9 and all(new.keys().isdisjoint(c.frozen()[1])
         for c in (exam.source,exam.prior,exam,previous)), 'wrong size or duplicated questions')
    need(tuple(api.ending(o) for o in api.ORDERS[3:])==endpoint.SUFFIXES, 'disallowed menu')
    return new, sorted(pilot)


def packets(archive):
    previous.packets(archive)
    imgs = exam.images(archive)
    pins = {}
    for k,q in selected()[0].items():
        raw = api.api.payload(q,imgs)[:-1]
        need(endpoint.unpack(raw)[:3]==(2,k,q['text']), 'worker input mismatch')
        pins[k] = sha(raw)
    return pins


def schedule(pins):
    qs, pilot = selected()
    values = set(pins.values())
    need(pins.keys()==qs.keys() and len(values)==177 and all(map(exam.source.rebuild.valid_hash,values)) and
         all(values.isdisjoint(c.packet_pins().values()) for c in (exam.source,exam.prior,exam)),
         'unregistered, malformed or repeated wire bytes')
    workers = {m:endpoint.profile(m) for m in MODELS}
    for m, old in zip(MODELS,(previous,exam),strict=True):
        spec = old.frozen()[0]['worker']
        need(set(workers[m])==set(spec) and all(spec[k]==v for k,v in workers[m].items() if k!='sources') and
             all(workers[m]['sources'][k]==v for k,v in spec['sources'].items()), 'incompatible worker')
    return dict(schema='rua-balanced-three-tool-v1', workers=workers, old=pin(previous.frozen()[0]),
                visible=pin(qs), packets=pin(pins), pilot=pilot, rest=sorted(set(qs)-set(pilot)))


@lru_cache(None)
def frozen():
    pins = read(HERE/'packets.json')
    spec = schedule(pins)
    need(encode(spec)==encode(read(HERE/'plan.json')), 'changed experiment')
    return spec,selected()[0],pins


def verify(model, part, doc):
    spec,qs,pins = frozen()
    need(model in MODELS and part in PARTS and set(doc)=={'model','part','roster','calls','rows','gate'} and
         doc['model']==model and doc['part']==part and doc['roster']==pin(spec) and
         len(doc['calls'])==len(doc['rows'])==len(spec[part]), 'incomplete or unexpected return')
    gate = doc['gate']
    need(set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(spec['workers'][model]) and
         len(gate['checks'])==2, 'different model or setup')
    worker = endpoint.WORKERS[model]
    raw = worker.synthetic()
    stage,k,txt,_ = endpoint.unpack(raw)
    for c in gate['checks']:
        need(c['answer'] in (*worker.WORDS[stage],'INVALID') and type(c['stage']) is int,'unknown warmup')
        exam.source.call_fields(c,k,stage,txt,sha(raw),c['answer'])
    a,b = [{k:v for k,v in row.items() if k!='local_ns'} for row in gate['checks']]
    need(a==b, 'unstable gate')
    for k,r,c in zip(spec[part],doc['rows'],doc['calls'],strict=True):
        need(set(r)=={'question','answer','packet','wait_ns'} and (r['question'],r['packet'])==(k,pins[k]) and
             type(c['stage']) is int and type(r['wait_ns']) is int and r['wait_ns']>0 and
             r['answer'] in (*api.WORDS,'INVALID'), 'unbound or malformed response')
        exam.source.call_fields(c,k,2,qs[k]['text'],pins[k],r['answer'])
    return pin(a)


def seal(path, model, part, archive):
    spec,_,pins = frozen()
    rows = read(path/'answers.json')
    need(packets(archive)==pins and not (path/'pending.json').exists() and
         len(list(path.glob('*.sent')))==len(spec[part]), 'open exchange or changed frames')
    for i,r in enumerate(rows):
        need(read(path/f'{i:03d}.sent')==dict(question=r['question'],packet=pins[r['question']]) and
             read(path/f'{i:03d}.json')==r, 'exchange mismatch')
    calls = [json.loads(line) for line in (path/'calls.jsonl').read_bytes().splitlines()]
    doc = dict(model=model,part=part,roster=pin(spec),gate=read(path/'gate.json'),rows=rows,calls=calls)
    verify(model,part,doc)
    return doc


def load(model, part):
    need(model in MODELS and part in PARTS,'unknown part')
    if part=='pilot':
        raw = (HERE/f'{model}-pilot.json').read_bytes().replace(b'\r\n',b'\n')
    else:
        raw = gzip.decompress((HERE/f'{model}-rest.json.gz').read_bytes())
    doc = json.loads(raw)
    need(raw==encode(doc)+b'\n', 'noncanonical receipt')
    return doc,verify(model,part,doc)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--freeze',type=Path,metavar='PRIVATE_FRAMES')
    p.add_argument('--worker',choices=MODELS)
    args = p.parse_args()
    if args.freeze:
        pins = packets(args.freeze)
        spec = schedule(pins)
        save(HERE/'packets.json',pins)
        save(HERE/'plan.json',spec)
    print('protocol',pin(frozen()[0]))
    if args.worker:
        for part in PARTS:
            doc,sig = load(args.worker,part)
            print(args.worker,part,len(doc['rows']),pin(doc),sig)
            if part=='pilot':
                first = sig
            else:
                need(sig==first,'restarted process mismatch')
