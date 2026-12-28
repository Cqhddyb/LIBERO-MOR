"""Freeze the visible question set; only evaluate on complete, bound replies."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import sys

import rebuild192 as rebuild
from plan192 import HERE, bank, encode, locked, need, read, save, sha, task
import vla_diag_rua_return_check as api
import infer192 as endpoint

PILOT = 'edbaae32e356b940883f3277760d3d78d14bb8d549f263721492b36b1992af55'
REST = 'cdb929ee57ba434ab401777f581be6b2a123087af859c8a81fd4df376097469d'


@lru_cache(None)
def frames():
    a,b = read(HERE/'pilot.json'),read(HERE/'rest.json')
    need(sha(encode(a))==PILOT and sha(encode(b))==REST and len(a)==2 and len(b)==46, 'changed images')
    return [rebuild.verify(i,d) for i,d in enumerate(a+b)]


def images(archive):
    data = {api.digest(api.GRAY):api.GRAY}
    for i,doc in enumerate(frames()):
        raw = (archive/f'{i}.rgb').read_bytes()
        for pin,view in zip(doc['rgb'],rebuild.images(raw,doc),strict=True):
            need(data.setdefault(pin,view.tobytes())==view.tobytes(), 'image mismatch')
    return data


def examples():
    pairs = []
    groups = {k:[] for k in ('matched_origin',*bank.ARENAS,'tbd_positive','molmo_positive')}
    for j,pair in enumerate(locked()[0]['pairs']):
        t = task(2*j)[0]
        item = dict(instruction=t.prompt)
        for i in (2*j,2*j+1):
            other,_,m = task(i)
            need(other==t, 'different request')
            item[m['label']] = frames()[i]['rgb']
            if m['label']=='positive':
                groups[m['source']+'_positive'].append(j)
        if pair['matched_origin']:
            groups['matched_origin'].append(j)
        groups[t.scene.arena].append(j)
        pairs.append(item)
    return pairs,groups


def schedule():
    pairs,_ = examples()
    qs,cells = api.grid(pairs)
    first = set(cells[0].values())
    need(len(first)==6 and len({c[label,k] for c in cells for label in api.VIEWS[:2] for k in (0,1)})==96,
         'duplicate visible endpoint')
    # The individual question ID binds its visible text and two rendered byte strings, not a position.
    return dict(schema=api.VERSION,physical=locked()[1],frames=[PILOT,REST],pilot=sorted(first),
                rest=sorted(qs.keys()-first),worker=endpoint.profile()),qs


@lru_cache(None)
def frozen():
    spec,questions = schedule()
    need(encode(spec)==encode(read(HERE/'inputs.json')), 'different questions or endpoint profile')
    return spec,questions


@lru_cache(None)
def packet_pins():
    data = read(HERE/'packets.json')
    need(sha(encode(data))=='e72c7f81f1088873638b4ad539ad35e3ec30823c9506522563a0824ed84c394d'
         and data.keys()==frozen()[1].keys(), 'changed packet commitments')
    return data


def verify_packets(archive):
    spec,qs = frozen()
    data = images(archive)
    packets = {}
    for k in spec['pilot']+spec['rest']:
        raw = api.payload(qs[k],data)[:-1]
        stage,q,text,_ = endpoint.unpack(raw)
        need((stage,q,text)==(2,k,qs[k]['text']), 'wrong visible packet')
        packets[q] = sha(raw)
    need(packets==packet_pins() and len(set(packets.values()))==len(qs), 'duplicate packet')
    return packets


def transcript(rows,ids):
    out = {}
    need(type(rows) is list and len(rows)==len(ids),'partial answers')
    for k,r in zip(ids,rows,strict=True):
        need(set(r)=={'answer','question','wait_ns','packet'} and r['question']==k and k not in out and
             r['answer'] in (*api.WORDS,'INVALID') and r['packet']==packet_pins()[k] and
             type(r['wait_ns']) is int and r['wait_ns']>0,'unbound answer')
        out[k] = r['answer']
    return out


def score(rows):
    spec,qs = frozen()
    answers = transcript(rows,spec['pilot']+spec['rest'])
    pairs,groups = examples()
    return api.grade(pairs,answers,groups)


def call_fields(c,k,stage,txt,packet,answer):
    need(set(c)==set('answer stage question prompt response packet tokens input_tokens local_ns'.split()) and
         (c['question'],c['stage'],c['prompt'],c['packet'],c['answer'])==(k,stage,sha(txt.encode()),packet,answer) and
         rebuild.valid_hash(c['response']) and all(type(c[x]) is int and c[x]>0 for x in ('input_tokens','tokens','local_ns'))
         and c['tokens']<=endpoint.LIMITS[stage], 'changed question, timing or model response')


def verify(part,doc,packets=None):
    spec,qs = frozen()
    need(part in ('pilot','rest') and set(doc)=={'roster','part','gate','rows','calls'} and
         doc['part']==part and doc['roster']==sha(encode(spec)), 'incorrect roster')
    gate = doc['gate']
    need(set(gate)=={'checks','profile'} and encode(gate['profile'])==encode(spec['worker']) and
         len(gate['checks'])==2, 'different worker or warmup')
    warm = endpoint.model.synthetic()
    stage,k,txt,_ = endpoint.unpack(warm)
    for c in gate['checks']:
        need(c['answer'] in (*endpoint.model.WORDS[stage],'INVALID'), 'synthetic vocabulary')
        call_fields(c,k,stage,txt,sha(warm),c['answer'])
    a,b = [{k:v for k,v in c.items() if k!='local_ns'} for c in gate['checks']]
    need(a==b, 'synthetic drift')
    answers = transcript(doc['rows'],spec[part])
    for r,c in zip(doc['rows'],doc['calls'],strict=True):
        k = r['question']
        call_fields(c,k,2,qs[k]['text'],r['packet'],answers[k])
        if packets is not None:
            need(packets[k]==r['packet'], 'wrong packet bytes')
    return sha(encode(a))


def seal(path,part,archive):
    spec,_ = frozen()
    rows = read(path/'answers.json')
    need(not (path/'pending.json').exists() and len(list(path.glob('*.sent')))==len(spec[part]), 'unresolved reply')
    for i,r in enumerate(rows):
        need(read(path/f'{i:03d}.sent')==dict(question=r['question'],packet=r['packet']) and
             read(path/f'{i:03d}.json')==r,'missing reservation or changed host reply')
    calls = [json.loads(line) for line in (path/'calls.jsonl').read_bytes().splitlines()]
    doc = dict(roster=sha(encode(spec)),part=part,gate=read(path/'gate.json'),rows=rows,calls=calls)
    verify(part,doc,verify_packets(archive))
    return doc


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'inputs.json',schedule()[0])
    doc,qs = frozen()
    print('questions',len(qs),'pilot',len(doc['pilot']),'spec',sha(encode(doc)))
    if sys.argv[1:2]==['--check-images']:
        print('packet digests',sha(encode(verify_packets(Path(sys.argv[2])))))
