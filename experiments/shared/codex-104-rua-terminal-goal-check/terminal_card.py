"""Check the original autonomous declarations and read-only goal contrasts separately."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re

from terminal_probe import (ARMS, HERE, INPUT_PIN, PROTOCOL, encode, frozen, need, online,
                            prepare, sha, sources, strict, wire, write)
from feedback import ipc, validate_gate
from vla_diag_rua_completion import completion, contrast, fraction

WORKER = '2f5daca272907b7489c21c6dd9d525fc00ae5e356767bc1fd0a991f22108139f'


def verify(doc):
    inputs = frozen()
    rows,old = sources()
    need(inputs['rows']==[d for d,_,_ in rows] and doc['protocol']==PROTOCOL and
         doc['input_sha256']==INPUT_PIN,'unregistered sample')
    prompts = {v['identity']:v['prompt'] for d,_,_ in rows for v in d['arms'].values()}
    calls = doc['calls']
    need(set(calls)==set(inputs['queries'])==set(prompts)-set(old) and len(calls)==80,
         'duplicate, missing or repeated call')
    need(set(doc['gates'])=={v['gate'] for v in calls.values()},'model mismatch')
    for pin,g in doc['gates'].items():
        validate_gate(g)
        need(sha(encode(g))==pin and g['threads']==8 and g['torch']=='2.11.0+cu128' and
             g['transformers']=='4.57.6','incorrect deployment')
    meters = []
    answers = dict(old)
    for key,call in calls.items():
        reply,meter = call['reply'],call['usage']
        wire.check(3,reply)
        need(call['manifest']==WORKER and re.fullmatch('obs-[0-9a-f]{16}',call['snapshot']) and
             re.fullmatch('[0-9a-f]{64}',call['trace']), 'not the registered terminal worker')
        need(reply['query']==inputs['queries'][key] and call['prompt']==prompts[key] and
             type(call['input_tokens']) is int and call['input_tokens']>0,'wrong terminal question')
        need(meter['source']=='gateway' and meter['method']=='api.model.call' and
             meter['response_sha256']==ipc.digest(reply) and math.isfinite(meter['latency_ms']) and
             meter['latency_ms']>=reply['ms'] and meter['tokens']==call['input_tokens']+reply['tokens'],
             'usage mismatch')
        meters.append(meter)
        answers[key] = reply['choice']
    need(len({m['call_id'] for m in meters})==len(calls),'reused invoice')
    ipc.external.validate_model_usage(dict(by_source=dict(gateway=meters,policy=[])))
    cases = []
    for d,_,physical in rows:
        case = {k:d[k] for k in ('parent','init','index','fault','history','switch')}
        for arm,v in d['arms'].items():
            case[arm] = dict(goal=v['goal'],check=strict(physical,v['goal']),answer=answers[v['identity']])
        cases.append(case)
    return cases


def event(r,arm='original'):
    v = r[arm]
    return v['check'],v['answer']


def panel(cases):
    metrics = {k:completion(event(r,k) for r in cases) for k in ARMS}
    changed_goal = {k:contrast((event(r),event(r,k)) for r in cases) for k in ARMS if k!='original'}
    feedback = []
    for a,b in zip(cases[::2],cases[1::2],strict=True):
        need(not a['fault'] and b['fault'] and a['index']+1==b['index'] and a['init']==b['init'] and
             a['original']['goal']==b['original']['goal'] and a['switch']==b['switch'],'unpaired interruption')
        if a['history']==b['history']:
            feedback.append((event(a),event(b)))
    return dict(cases=len(cases),questions=metrics,goal_contrasts=changed_goal,
                same_tool_history=fraction(len(feedback),len(cases)//2),normal_vs_interrupted=contrast(feedback))


def summary(doc):
    cases = verify(doc)
    groups = {k:panel([cases[i] for i in span]) for k,span in online.PANELS.items()}
    groups['combined'] = panel(cases)
    primary = groups['combined']['questions']['original']
    parent = json.loads((online.HERE/'card.json').read_bytes())['panels']['combined']['online_8b']['all']
    need(primary['physical']==parent['strict'] and primary['verified_done']==parent['declaration']['done_and_strict'],
         'live score changed')
    calls = list(doc['calls'].values())
    return dict(protocol=PROTOCOL,input_sha256=INPUT_PIN,ledger_sha256=sha(encode(doc)+b'\n'),
                official_aspire=False,added_physical_trials=0,reused_online_answers=len(cases),fresh_calls=len(calls),
                input_tokens=sum(r['input_tokens'] for r in calls),output_tokens=sum(r['reply']['tokens'] for r in calls),
                model_s=round(math.fsum(r['reply']['ms'] for r in calls)/1000,6),
                host_wait_s=round(math.fsum(r['usage']['latency_ms'] for r in calls)/1000,6),
                panels=groups,cases=cases)


def export(private, directory):
    need(not list(directory.glob('*.pending')) and prepare(private)[0]==frozen(),'incomplete or changed inputs')
    doc = dict(protocol=PROTOCOL,input_sha256=INPUT_PIN,
               calls={p.stem:json.loads(p.read_bytes()) for p in directory.glob('*.json')},
               gates={p.stem:json.loads(p.read_bytes()) for p in directory.glob('*.gate')})
    result = summary(doc)
    need(not (HERE/'decisions.json').exists() and not (HERE/'card.json').exists(),'already published')
    write(HERE/'decisions.json',doc)
    write(HERE/'card.json',result)


def check():
    result = summary(json.loads((HERE/'decisions.json').read_bytes()))
    need(encode(result)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),'card mismatch')
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',nargs=2,type=Path,metavar=('PRIVATE_INPUTS','PRIVATE_RESULTS'))
    args = ap.parse_args()
    if args.export:
        export(*args.export)
    result = check()
    print({k:v for k,v in result.items() if k not in ('panels','cases')})
    for name,p in result['panels'].items():
        print(name,'same history',p['same_tool_history'],'feedback',p['normal_vs_interrupted']['flipped'])
        for arm,q in p['questions'].items():
            print(arm, 'physical',q['physical'],'verified',q['verified_done'],'false DONE', q['false_done_among_done'],
                  'paired',p['goal_contrasts'].get(arm,{}).get('flipped'))
