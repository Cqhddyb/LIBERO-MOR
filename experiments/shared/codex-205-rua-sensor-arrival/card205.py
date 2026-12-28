"""Audit what reached the two frozen, text-only decision workers and compare ordered pairs."""
import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-204-rua-episode-memory'))
import card204 as panel
from card204 import api,encode,need,pin,read,save
import infer205 as worker
from infer205 import MODELS,sha

ORDERS = ('ordered','late')
PARTS = ('pilot','rest')
SOURCE = 'f27df9c52304be8d5e36bd0b1d98f24889d3302bae5ea0b4451d58222406cb16'


@lru_cache(None)
def trial(part,order):
    need(part in PARTS and order in ORDERS,'unregistered setting')
    plan = panel.locked()
    need(pin(plan)==SOURCE,'changed source')
    subset = panel.part(plan,part)
    return subset if order=='ordered' else api.delayed(subset)


def messages(p):
    chain,seen = sha(b'rua-arrival-events-v1'),[]
    for _,_,_,event in api.schedule(p):
        chain = pin([chain,pin(event)])
        if event['op']=='OBSERVE':
            seen.append(event)
        if event['op']=='DECIDE':
            yield dict(chain=chain,prompt=sha(worker.prompt(seen).encode()))
            seen = []


def build():
    inputs = {}
    for part in PARTS:
        inputs[part] = {}
        for order in ORDERS:
            p = trial(part,order)
            items = list(messages(p))
            inputs[part][order] = dict(roster=api.register(p),calls=len(items),inputs=pin(items))
        need(inputs[part]['ordered']['inputs']!=inputs[part]['late']['inputs'],'missing manipulation')
    return dict(schema='rua-sensor-arrival-v1',source=SOURCE,inputs=inputs,
                workers={m:worker.profile(m) for m in MODELS})


@lru_cache(None)
def locked():
    spec = read(HERE/'registration.json')
    need(encode(spec)==encode(build()),'changed worker or event order')
    return spec


def validate(call,expected):
    need(type(call) is dict and set(call)==set(expected)|{'input_tokens','encoded','output','decoded','local_ns'}
         and all(call[k]==v for k,v in expected.items()) and api.valid(call['encoded'])
         and type(call['decoded']) is str and len(call['decoded'])<=512
         and type(call['input_tokens']) is int and 0<call['input_tokens']<1024
         and type(call['output']) is list and 0<len(call['output'])<=worker.LIMIT
         and all(type(i) is int and 0<=i<200000 for i in call['output'])
         and type(call['local_ns']) is int and call['local_ns']>0,'unbound model call')
    return {k:v for k,v in call.items() if k!='local_ns'}


def verify(part,model,order,doc):
    spec = locked()
    p = trial(part,order)
    need(model in MODELS and type(doc) is dict and set(doc)=={'spec','gate','transcript','calls'} and
         doc['spec']==pin(spec),'wrong experiment')
    meta = spec['inputs'][part][order]
    api.verify(p,meta['roster'],doc['transcript'])
    gate = doc['gate']
    need(type(gate) is dict and set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(spec['workers'][model])
         and type(gate['checks']) is list and len(gate['checks'])==4,'wrong model or calibration count')
    checks = [validate(x,dict(prompt=sha(worker.CALIBRATION.encode()))) for x in gate['checks']]
    need(checks[2]==checks[3],'nondeterministic gate')
    prompts = list(messages(p))
    need(pin(prompts)==meta['inputs'] and type(doc['calls']) is list and len(doc['calls'])==meta['calls'],
         'missing or reordered sessions')
    for row,c,expected in zip(doc['transcript']['rows'][3::4],doc['calls'],prompts,strict=True):
        validate(c,expected)
        raw = c['decoded'].strip().upper()
        need(c['local_ns']<=row['wait_ns'] and row['answer']==(raw if raw in worker.WORDS else 'INVALID'),
             'different reply or clock boundary')
    return pin(checks[2])


def seal(part,model,order,directory):
    need(not (directory/'pending.json').exists(),'unresolved attempt')
    t = read(directory/'transcript.json')
    for i,row in enumerate(t['rows']):
        need(encode(read(directory/f'{i:04d}.json'))==encode(row) and
             read(directory/f'{i:04d}.sent')=={k:row[k] for k in ('index','question','prior')},'missing host ticket')
    rows = (directory/'calls.jsonl').read_bytes().splitlines(keepends=True)
    calls = [json.loads(x,object_pairs_hook=api.wire.strict_object) for x in rows]
    need(all(encode(c)+b'\n'==x for c,x in zip(calls,rows,strict=True)),'noncanonical call')
    doc = dict(spec=pin(locked()),transcript=t,gate=read(directory/'gate.json'),calls=calls)
    verify(part,model,order,doc)
    return doc


def audit(parts):
    need(set(parts)=={'pilot'} or set(parts)==set(PARTS),'pilot required')
    for group in parts.values():
        need(set(group)==set(MODELS) and all(set(d)==set(ORDERS) for d in group.values()),'incomplete worker grid')
    outputs = {}
    for model in MODELS:
        checks,ledger,cost,seen = set(),{}, {},{}
        for order in ORDERS:
            ledger[order],calls,gate_calls = [],[],[]
            for part in PARTS:
                if part not in parts:
                    continue
                doc = parts[part][model][order]
                checks.add(verify(part,model,order,doc))
                p = trial(part,order)
                ledger[order].append((p,pin(p),doc['transcript']))
                calls.extend(doc['calls'])
                gate_calls.extend(doc['gate']['checks'])
            for c in calls:
                pair = (c['encoded'],c['input_tokens'])
                need(seen.setdefault(c['prompt'],pair)==pair,'tokenization changed')
            cost[order] = dict(decisions=len(calls),unique_prompts=len({c['prompt'] for c in calls}),
                local_ns=sum(c['local_ns'] for c in calls),input_tokens=sum(c['input_tokens'] for c in calls),
                output_tokens=sum(len(c['output']) for c in calls),setup_generations=len(gate_calls),
                decision_wait_ns=sum(r['wait_ns'] for _,_,t in ledger[order] for r in t['rows'][3::4]))
        need(len(checks)==1 and len(seen)==len(set(seen.values())),'unstable control or identical prompt encodings')
        outputs[model] = dict(calibration=checks.pop(),cost=cost,**api.compare(ledger['ordered'],ledger['late']))
    return dict(registration=pin(locked()),bindings={k:pin(v) for k,v in parts.items()},models=outputs,
                new_physical_episodes=0,modality='timestamps_and_openings')


def load(part):
    need(part in PARTS,'unknown stage')
    raw = ((HERE/'pilot.json').read_bytes().replace(b'\r\n',b'\n') if part=='pilot' else
           gzip.decompress((HERE/'rest.json.gz').read_bytes()))
    data = json.loads(raw,object_pairs_hook=api.wire.strict_object)
    need(encode(data)+b'\n'==raw,'unnormalized ledger')
    return data


def coverage():
    """Descriptive support check added after collection. Not another performance estimate."""
    plan = panel.locked()
    result = {}
    for split in ('dev','transfer'):
        pairs = [p for p in plan['pairs'] if p['split']==split]
        p = dict(plan,pairs=pairs)
        types = {(x['early'],x['normal']['late'],x['blocked']['late']) for x in pairs}
        result[split] = dict(unique_pairs=len(types),equal_openings={
            side:sum(x['early']==x[side]['late'] for x in pairs) for side in api.SIDES},
            unique_prompts_by_order=[len({row['prompt'] for row in messages(q)}) for q in (p,api.delayed(p))])
    return result


def check(write=False):
    c = audit({k:load(k) for k in PARTS})
    if write:
        save(HERE/'card.json',c)
    need(encode(c)==encode(read(HERE/'card.json')),'different score')
    return c


def display(card):
    print('205 | actual decisions on recorded openings, not robot success')
    print('205 | visible support, not independent trials',coverage())
    for model,v in card['models'].items():
        print(model,'| four correct per transfer pair, ordered then late',
              *(v[k]['results']['transfer']['passed_both_checks'] for k in ORDERS),
              '| paired',v['paired']['transfer'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--write',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'registration.json',build())
        print(pin(locked()))
    elif args.pilot:
        print(audit({'pilot':load('pilot')})['bindings'])
    else:
        card = check(args.write)
        print(pin(card))
        display(card)
