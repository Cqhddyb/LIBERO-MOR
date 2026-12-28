"""Freeze only the visible inputs. Do not load any physical continuation results."""
from functools import lru_cache
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-198-rua-return-action-choice'))
import exam198 as prior
from exam198 import encode, images, need, read, save, sha, source
import infer200 as endpoint
import vla_diag_rua_delegation as api

PAIR_IDS = tuple(j for j in range(24) if j!=21)


def examples():
    pairs = source.examples()[0]
    need(len(pairs)==24,'unknown return roster')
    return [pairs[j] for j in PAIR_IDS]


def schedule():
    qs,cells = api.grid(examples())
    pilot = set(cells[0].values())
    spec,existing = prior.frozen()
    worker = endpoint.profile()
    need(len(pilot)==9 and qs.keys().isdisjoint(existing) and qs.keys().isdisjoint(source.frozen()[1]) and
         all(worker[k]==spec['worker'][k] for k in ('model','device','threads','dtype','decoder','limits','torch',
                'transformers','warmups')) and endpoint.WORDS==api.WORDS,'worker drift or repeated question')
    return dict(schema=api.VERSION,source=sha(encode(spec)),worker=worker,pairs=list(PAIR_IDS),
                pilot=sorted(pilot),rest=sorted(set(qs)-pilot)),qs


@lru_cache(None)
def frozen():
    spec,qs = schedule()
    need(encode(read(HERE/'inputs.json'))==encode(spec),'changed input roster')
    return spec,qs


def packet_set(archive):
    prior.verify_packets(archive)
    data = images(archive)
    pins = {}
    for k,item in frozen()[1].items():
        raw = api.api.payload(item,data)[:-1]
        need(endpoint.unpack(raw)[:3]==(2,k,item['text']),'query changed in transport')
        pins[k] = sha(raw)
    return pins


@lru_cache(None)
def packet_pins():
    pins = read(HERE/'packets.json')
    values = set(pins.values())
    need(pins.keys()==frozen()[1].keys() and len(pins)==len(values) and all(map(source.rebuild.valid_hash,values))
         and values.isdisjoint(prior.packet_pins().values()) and values.isdisjoint(source.packet_pins().values()),
         'duplicate or invalid packet')
    return pins


def verify_packets(archive):
    need(packet_set(archive)==packet_pins(),'different sensor files or wire')
    return packet_pins()


def verify(part,doc,packets=None):
    spec,qs = frozen()
    need(part in ('pilot','rest') and set(doc)=={'roster','part','gate','rows','calls'} and doc['part']==part and
         doc['roster']==sha(encode(spec)) and len(doc['rows'])==len(spec[part]),'unexpected replies')
    gate = doc['gate']
    need(set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(spec['worker']) and
         len(gate['checks'])==2,'different worker')
    warm = endpoint.model.synthetic()
    stage,key,text,_ = endpoint.unpack(warm)
    for c in gate['checks']:
        need(c['answer'] in (*endpoint.model.WORDS[stage],'INVALID'),'invalid control')
        source.call_fields(c,key,stage,text,sha(warm),c['answer'])
    a,b = [{k:v for k,v in c.items() if k!='local_ns'} for c in gate['checks']]
    need(a==b,'unstable worker')
    for k,r,c in zip(spec[part],doc['rows'],doc['calls'],strict=True):
        need(set(r)=={'question','answer','wait_ns','packet'} and r['question']==k and
             r['answer'] in (*api.WORDS,'INVALID') and r['packet']==packet_pins()[k] and
             type(r['wait_ns']) is int and r['wait_ns']>0,'unbound reply')
        source.call_fields(c,k,2,qs[k]['text'],r['packet'],r['answer'])
        if packets is not None:
            need(packets[k]==r['packet'],'different wire bytes')
    return sha(encode(a))


def seal(path,part,archive):
    spec,_ = frozen()
    rows = read(path/'answers.json')
    need(not (path/'pending.json').exists() and len(list(path.glob('*.sent')))==len(spec[part]),'open response')
    for i,r in enumerate(rows):
        need(read(path/f'{i:03d}.sent')==dict(question=r['question'],packet=r['packet']) and
             read(path/f'{i:03d}.json')==r,'unmatched response')
    calls = [json.loads(line) for line in (path/'calls.jsonl').read_bytes().splitlines()]
    doc = dict(roster=sha(encode(spec)),part=part,gate=read(path/'gate.json'),rows=rows,calls=calls)
    verify(part,doc,verify_packets(archive))
    return doc


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--freeze':
        save(HERE/'inputs.json',schedule()[0])
        save(HERE/'packets.json',packet_set(Path(sys.argv[2])))
    doc,qs = frozen()
    print(len(qs),len(doc['pilot']),sha(encode(doc)),sha(encode(packet_pins())))
