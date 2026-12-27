"""Recount the language-history intervention. Do not infer physical success from a tool choice."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re

from history_probe import (ARMS, HERE, INPUT_PIN, PROTOCOL, SIDES, encode, frozen, need,
                           online, prepare, sha, source, wire, write)
from feedback import ipc, validate_gate

WORKER = 'a1c32c4a6ab7d4ceb042fa4122a26c7deda88d9f08557bd024828fd74acf0b26'  # same as 099


def verify(doc):
    inputs = frozen()['rows']
    sources, used_packets = source()
    need(doc['protocol']==PROTOCOL and doc['input_sha256']==INPUT_PIN, 'wrong experiment')
    calls = doc['calls']
    need(len(calls)==36 and set(calls)=={r['identity'] for r in inputs}, 'missing or duplicate calls')
    need(set(doc['gates']) == {v['gate'] for v in calls.values()}, 'unbound model profile')
    for key, gate in doc['gates'].items():
        validate_gate(gate)
        need(sha(encode(gate))==key and gate['threads']==8 and gate['torch']=='2.11.0+cu128'
             and gate['transformers']=='4.57.6', 'different inference environment')
    pairs, meters = [], []
    for row, (expected, _, _, original) in zip(inputs,sources,strict=True):
        need(row==dict(expected,query=row['query']) and row['query'] not in used_packets, 'changed request')
        used_packets.add(row['query'])
        v = calls[row['identity']]
        reply, meter = v['reply'],v['usage']
        wire.check(2,reply)
        need(v['manifest']==WORKER and re.fullmatch('[0-9a-f]{64}',v['trace']) and
             re.fullmatch('obs-[0-9a-f]{16}',v['snapshot']), 'worker mismatch')
        need(reply['query']==row['query'] and v['prompt']==row['prompt'] and
             type(v['input_tokens']) is int and v['input_tokens']>0, 'unbound answer')
        need(meter['method']=='api.model.call' and meter['response_sha256']==ipc.digest(reply) and
             meter['tokens']==v['input_tokens']+reply['tokens'] and math.isfinite(meter['latency_ms'])
             and meter['latency_ms']>=reply['ms'], 'inconsistent meter')
        meters.append(meter)
        tags = {k:row[k] for k in ('init','goal','original')}
        if row['side']=='normal':
            pairs.append(dict(**tags,keep={},correction={}))
        pair = pairs[-1]
        arm = row['original']
        other = ARMS[1-ARMS.index(arm)]
        need(all(pair[k]==v for k,v in tags.items()) and row['side'] not in pair[arm], 'wrong pair')
        pair[arm][row['side']] = original
        pair[other][row['side']] = reply['choice']
    need(len({v['call_id'] for v in meters})==36, 'reused request id')
    ipc.external.validate_model_usage(dict(by_source=dict(gateway=meters,policy=[])))
    need(len(pairs)==18 and all(set(p[arm])==set(SIDES) for p in pairs for arm in ARMS), 'unpaired sides')
    return pairs


def panel(pairs):
    result = dict(pairs=len(pairs))
    for arm in ARMS:
        cells = [p[arm] for p in pairs]
        scores = {side:dict(Counter(x[side] for x in cells)) for side in SIDES}
        scores['both_correct'] = online.rate(sum((c['normal'],c['fault'])==('RETRACT','RETRY') for c in cells),len(cells))
        result[arm] = scores
    changes = {}
    for side in SIDES:
        table = Counter((p['keep'][side],p['correction'][side]) for p in pairs)
        changes[side] = dict(changed=online.rate(sum(n for (a,b),n in table.items() if a!=b),len(pairs)),
                             keep_to_correction={f'{a}->{b}':n for (a,b),n in table.items()})
    result['changes'] = changes
    return result


def summary(doc):
    pairs = verify(doc)
    panels = dict(combined=panel(pairs), development=panel([p for p in pairs if p['init']==1]),
                  other_starts=panel([p for p in pairs if p['init']!=1]))
    for arm in ARMS:
        panels['original_'+arm] = panel([p for p in pairs if p['original']==arm])
    values = list(doc['calls'].values())
    return dict(protocol=PROTOCOL, input_sha256=INPUT_PIN, ledger_sha256=sha(encode(doc)+b'\n'),
                official_aspire=False, added_physical_trials=0, reused_source_answers=len(pairs)*2,
                fresh_calls=len(values), input_tokens=sum(r['input_tokens'] for r in values),
                generated_tokens=sum(r['reply']['tokens'] for r in values),
                host_inference_wait_s=round(math.fsum(r['usage']['latency_ms'] for r in values)/1000,6),
                panels=panels, pairs=pairs)


def export(private,out):
    need(not list(out.glob('*.pending')), 'pending attempt')
    expected, _ = prepare(private)
    need(frozen()==expected, 'different inputs')
    doc = dict(protocol=PROTOCOL,input_sha256=INPUT_PIN,
               gates={p.stem:json.loads(p.read_bytes()) for p in out.glob('*.gate')},
               calls={p.stem:json.loads(p.read_bytes()) for p in out.glob('*.json')})
    report = summary(doc)
    need(not (HERE/'card.json').exists() and not (HERE/'decisions.json').exists(), 'already exported')
    write(HERE/'decisions.json',doc)
    write(HERE/'card.json',report)


def check():
    report = summary(json.loads((HERE/'decisions.json').read_bytes()))
    need(encode(report)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'), 'card drift')
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',nargs=2,type=Path,metavar=('PRIVATE_PACKETS','NEW_RECEIPTS'))
    args = ap.parse_args()
    if args.export:
        export(*args.export)
    result = check()
    print({k:v for k,v in result.items() if k not in ('pairs','panels')})
    for name, p in result['panels'].items():
        print(name,p)
