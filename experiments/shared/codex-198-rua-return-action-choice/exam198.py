"""Precommit the visible questions without any loader for the new measured continuations."""
from functools import lru_cache
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-192-rua-learned-return-check'))
import exam192 as source
from exam192 import encode, images, need, read, save, sha
import infer198 as endpoint
import vla_diag_rua_return_action as api


def schedule():
    qs,cells = api.grid(source.examples()[0])
    first = set(cells[0].values())
    spec,_ = source.frozen()
    worker = endpoint.profile()
    need(len(qs)==122 and len(first)==6 and set(qs).isdisjoint(spec['pilot']+spec['rest']) and
         all(worker[k]==spec['worker'][k] for k in ('model','device','threads','dtype','decoder','limits','torch',
                'transformers','warmups')) and endpoint.WORDS==api.WORDS,'incompatible inputs or worker settings')
    return dict(schema='rua-action-at-return-v1',source=sha(encode(spec)),worker=worker,
                pilot=sorted(first),rest=sorted(set(qs)-first)),qs


@lru_cache(None)
def frozen():
    spec,qs = schedule()
    need(encode(spec)==encode(read(HERE/'inputs.json')),'new roster')
    return spec,qs


def packet_set(archive):
    source.verify_packets(archive)
    data = images(archive)
    _,qs = frozen()
    pins = {}
    for k,q in qs.items():
        raw = api.api.payload(q,data)[:-1]
        stage,key,text,_ = endpoint.unpack(raw)
        need((stage,key,text)==(2,k,q['text']),'changed payload')
        pins[k] = sha(raw)
    need(len(set(pins.values()))==len(qs) and set(pins.values()).isdisjoint(source.packet_pins().values()),
         'duplicate packet')
    return pins


@lru_cache(None)
def packet_pins():
    pins = read(HERE/'packets.json')
    need(sha(encode(pins))=='d41b8f5723787c4c56b791d2d21f4137b7630bd9bcae1c82f71219873e9c3950' and
         pins.keys()==frozen()[1].keys() and all(map(source.rebuild.valid_hash,pins.values())) and
         len(set(pins.values()))==122 and set(pins.values()).isdisjoint(source.packet_pins().values()),'unbound packets')
    return pins


def verify_packets(archive):
    need(packet_set(archive)==packet_pins(),'changed pixels')
    return packet_pins()


def verify(part,doc,packets=None):
    spec,qs = frozen()
    need(part in ('pilot','rest') and set(doc)=={'roster','part','gate','rows','calls'} and doc['part']==part and
         doc['roster']==sha(encode(spec)) and len(doc['rows'])==len(spec[part]),'missing or unexpected replies')
    gate = doc['gate']
    need(set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(spec['worker']) and
         len(gate['checks'])==2,'unexpected worker')
    warm = endpoint.model.synthetic()
    stage,key,txt,_ = endpoint.unpack(warm)
    for c in gate['checks']:
        need(c['answer'] in (*endpoint.model.WORDS[stage],'INVALID'),'wrong gate')
        source.call_fields(c,key,stage,txt,sha(warm),c['answer'])
    a,b = [{k:v for k,v in c.items() if k!='local_ns'} for c in gate['checks']]
    need(a==b,'different response layer')
    for key,r,c in zip(spec[part],doc['rows'],doc['calls'],strict=True):
        need(set(r)=={'question','answer','wait_ns','packet'} and r['question']==key and
             r['answer'] in (*api.WORDS,'INVALID') and r['packet']==packet_pins()[key] and
             type(r['wait_ns']) is int and r['wait_ns']>0,'unbound reply')
        source.call_fields(c,key,2,qs[key]['text'],r['packet'],r['answer'])
        if packets is not None:
            need(packets[key]==r['packet'],'different wire bytes')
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
