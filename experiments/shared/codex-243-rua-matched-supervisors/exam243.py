"""Use exactly the frozen visible packet set and phase order from the 2B study. No new physical trials."""
import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-237-rua-unselected-delegation')]
import actions237 as small
from actions237 import e, PARTS, api, pin, encode, need, read, save
import actions235 as old
import gate235 as recovery
import infer243 as worker

PANEL = '47a19e824e4f505da89566993f97b222c43450f280b9f013798989e9e2e3dff6'
PRIOR = '98a5839261b5468fef53c130abfc7bc46505d882893d7115e1152aaf3adf4b7e'


@lru_cache(None)
def prior():
    original = old.check('8b')
    need(pin(original)==PRIOR and recovery.check()==recovery.GATE,'unsealed historical choices')
    phases = list(old.previous.prior.load())
    phases.extend(old.test.load('8b',part)[0] for part in PARTS)
    answers,calls = {},{}
    for phase in phases:
        need(phase['gate']['profile']['model']==recovery.profile()['model'],'different decision source')
        for r,c in zip(phase['rows'],phase['calls'],strict=True):
            k = r['question']
            need(k not in answers and all(r[f]==c[f] for f in ('question','packet','answer')) and
                 type(c['local_ns']) is int and 0<c['local_ns']<=r['wait_ns'], 'unbound old question or clock')
            answers[k],calls[k] = r,c
    need(len(answers)==354,'missing history')
    return answers,calls


def schedule():
    parent,qs,wires = e.frozen()
    answers,_ = prior()
    need(pin(parent)==PANEL and len(wires)==906 and sorted(answers.keys() & wires.keys())==parent['reuse'] and
         all(answers[k]['packet']==wires[k] for k in parent['reuse']), 'different old intersection or packet')
    need(len(parent['reuse'])==126 and set(qs)==wires.keys()-answers.keys() and
         len(qs)==780 and len(parent['pilot'])==18 and len(parent['rest'])==762 and
         sorted(parent['pilot']+parent['rest'])==sorted(qs) and
         not set(wires[k] for k in qs)&{r['packet'] for r in answers.values()}, 'changed phase or potential reissue')
    profile = worker.profile()
    sources = dict(profile['sources'])
    sources.pop('infer243.py')
    need(dict(profile,sources=sources)==recovery.profile() and profile['model']!=parent['worker']['model'],
         'worker drift or accidental use of 2B')
    return dict(parent,schema='rua-243-matched-supervisors-v1',parent=PANEL,prior=PRIOR,worker=profile,
                gate=recovery.GATE,runtime=recovery.LOCK)


@lru_cache(None)
def frozen():
    spec = schedule()
    need(encode(read(HERE/'plan.json'))==encode(spec),'changed 8B registration')
    return spec,*e.frozen()[1:]


def packets(archives):
    # Verify both independent decoders on the exact bytes, including the reused packets.
    _,qs,_,_,_,_ = e.selected()
    pixels = e.images(archives)
    wires = {}
    for k,q in qs.items():
        raw = api.api.payload(q,pixels)[:-1]
        need(worker.unpack(raw)[:3]==e.worker.unpack(raw)[:3]==(2,k,q['text']),'different decoder')
        wires[k] = e.sha(raw)
    need(wires==e.frozen()[2], 'different camera or payload bytes')
    return wires


def gate(value,config):
    need(set(value)=={'profile','checks'} and pin(value['profile'])==pin(config),'wrong supervisor')
    profile = dict(config,sources=dict(config['sources']))
    profile['sources'].pop('infer243.py')
    return recovery.gate(dict(value,profile=profile))


def verify(part,doc):
    spec,qs,wires = frozen()
    need(part in PARTS and set(doc)=={'roster','part','rows','calls','gate'} and doc['roster']==pin(spec) and
         doc['part']==part and len(doc['calls'])==len(doc['rows'])==len(spec[part]), 'missing or wrong receipt')
    need(gate(doc['gate'],spec['worker'])==spec['gate'],'restart mismatch')
    keys = spec[part]
    api.balance.answers({k:qs[k] for k in keys},{k:wires[k] for k in keys},doc['rows'])
    for k,r,c in zip(keys,doc['rows'],doc['calls'],strict=True):
        need(k==r['question'] and type(c['stage']) is int and type(c['local_ns']) is int and
             0<c['local_ns']<=r['wait_ns'], 'question order or nested time mismatch')
        e.test.exam.source.call_fields(c,k,2,qs[k]['text'],wires[k],r['answer'])
    return pin(doc)


def seal(path,part,archives):
    spec,_,wires = frozen()
    need(part in PARTS and not (path/'pending.json').exists() and len(list(path.glob('*.sent')))==len(spec[part])
         and packets(archives)==wires,'unresolved or changed exchange')
    rows = read(path/'answers.json')
    for i,r in enumerate(rows):
        need(read(path/f'{i:03d}.sent')==dict(question=r['question'],packet=wires[r['question']]) and
             read(path/f'{i:03d}.json')==r, 'exchange mismatch')
    calls = [json.loads(line,object_pairs_hook=api.forks.unique) for line in (path/'calls.jsonl').read_bytes().splitlines()]
    doc = dict(roster=pin(spec),part=part,gate=read(path/'gate.json'),calls=calls,rows=rows)
    verify(part,doc)
    return doc


def load(part):
    need(part in PARTS,'invalid part')
    raw = ((HERE/'pilot.json').read_bytes().replace(b'\r\n',b'\n') if part=='pilot' else
           gzip.decompress((HERE/'rest.json.gz').read_bytes()))
    doc = json.loads(raw)
    need(raw==encode(doc)+b'\n','receipt not canonical')
    return doc,verify(part,doc)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',type=Path,nargs=2,metavar=('CURRENT','PREVIOUS'))
    ap.add_argument('--verify',choices=PARTS)
    args = ap.parse_args()
    if args.freeze:
        spec = schedule()
        need(spec['packets']==pin(packets(args.freeze)), 'unbound inventory')
        save(HERE/'plan.json',spec)
    spec,qs,wires = frozen()
    print(pin(spec),pin(spec['worker']),len(wires),len(qs))
    if args.verify:
        print(args.verify,load(args.verify)[1])
