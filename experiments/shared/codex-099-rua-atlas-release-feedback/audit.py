"""Independent recount of the public inference ledger. Never run a model or a robot."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
from statistics import median

from feedback import (ARMS, HERE, PARENT, PROTOCOL, SIDES, encode, expected_meta, forks,
                      inputs, ipc, need, sha, sources, validate_gate, wire)
from run import MANIFEST, write


def check(doc):
    pairs = sources()
    need(doc['protocol'] == PROTOCOL and doc['parent_card'] == PARENT and
         sha(encode(doc['inputs'])) == MANIFEST, 'unregistered decision rows')
    for key,gate in doc['gates'].items():
        need(key == sha(encode(gate)), 'wrong gate hash')
        validate_gate(gate)
    calls = doc['calls']
    order = [(p,s,a) for p in pairs for s in SIDES for a in ARMS]
    need(len(calls) == len(order) == 90 and set(calls) == {r['identity'] for r in doc['inputs']}, 'missing calls')
    need(len({v['manifest'] for v in calls.values()}) == 1, 'worker changed')
    used = set()
    for meta,(pair,side,arm) in zip(doc['inputs'],order,strict=True):
        source = pair[side]
        need((meta['parent'],meta['arm']) == (source['key'],arm), 'selection drift')
        text = wire.text(expected_meta(pair,side,arm))
        need(sha(text.encode()) == meta['prompt'] and meta['identity'] == sha(encode([meta['prompt'],meta['rgb']])),
             'prompt or images changed')
        if arm == 'intact':
            need(meta['query'] == source['query'], 'intact input was not identical')
        if arm != 'mask_rgb':
            need(meta['rgb'] == source['rgb'] and meta['pixels'] == [0,0], 'unexpected pixel change')
        else:
            need(all(0 < p <= 128**2 for p in meta['pixels']), 'missing occlusion')
        result = calls[meta['identity']]
        reply, usage = result['reply'], result['usage']
        wire.check(2,reply)
        need(result['gate'] in doc['gates'] and result['prompt'] == meta['prompt'] and reply['query'] == meta['query']
             and type(result['input_tokens']) is int and result['input_tokens'] > 0, 'unbound response')
        need(re.fullmatch(r'obs-[0-9a-f]{16}',result['snapshot']) and all(re.fullmatch(r'[0-9a-f]{64}',result[k])
             for k in ('manifest','trace')), 'missing IPC evidence')
        need(usage['method'] == 'api.model.call' and usage['tokens'] == result['input_tokens']+reply['tokens'] and
             usage['response_sha256'] == ipc.digest(reply) and math.isfinite(usage['latency_ms']) and
             usage['latency_ms'] >= reply['ms'] and usage['call_id'] not in used, 'invalid usage')
        used.add(usage['call_id'])
        pair[side][arm] = reply['choice']
    ipc.external.validate_model_usage(dict(by_source=dict(gateway=[r['usage'] for r in calls.values()],policy=[])))
    return pairs


def panel(pairs, arm):
    cases = []
    for p in pairs:
        a,b = [p[side][arm] for side in SIDES]
        valid = 'INVALID' not in (a,b)
        cases.append(dict(init=p['normal']['init'],normal=a,fault=b,
                          responds=(a != b) if valid else None, correct_both=(a,b)==('RETRACT','RETRY'),
                          fork_id=p['branches'].get(b), fault_lookup_strict=p['strict'].get(b)))
    def tally(side):
        counts = Counter(r[side] for r in cases)
        return {t:counts[t] for t in (*forks.TOOLS,'INVALID')}
    def rate(key):
        eligible = [r[key] for r in cases if r[key] is not None]
        return dict(n=sum(eligible),d=len(eligible),rate=sum(eligible)/len(eligible) if eligible else None)
    return dict(pairs=len(pairs),normal=tally('normal'),fault=tally('fault'),both_correct=rate('correct_both'),
                legal_change=rate('responds'),fault_lookup_strict=rate('fault_lookup_strict'),
                retry_only=sum(p['strict']['RETRY'] and not p['strict']['RETRACT'] for p in pairs),cases=cases)


def summary(doc):
    pairs = check(doc)
    groups = {}
    for group in ('dev','rest','combined'):
        selected = [p for p in pairs if group == 'combined' or p['group'] == group]
        groups[group] = {arm:panel(selected,arm) for arm in ('original',*ARMS)}
        groups[group]['vs_intact'] = {arm: {s:sum(p[s][arm]!=p[s]['intact'] for p in selected)
                                             for s in SIDES} for arm in ('original','swap_opening','mask_rgb')}
    calls = list(doc['calls'].values())
    return dict(protocol=PROTOCOL, original='031 2B historical', agent='8B at the 2B decision prefixes',
                physical_trials_added=0, official_aspire=False, model_calls=len(calls),
                inference_ms_median=median(r['reply']['ms'] for r in calls),
                host_wait_ms_median=median(r['usage']['latency_ms'] for r in calls),
                input_tokens=sum(r['input_tokens'] for r in calls),generated_tokens=sum(r['reply']['tokens'] for r in calls),
                panels=groups)


def export(private, folder):
    need(not list(folder.glob('*.pending')), 'unacknowledged call')
    rows, _ = inputs(private)
    gates = {p.stem:json.loads(p.read_bytes()) for p in folder.glob('*.gate')}
    calls = {p.stem:json.loads(p.read_bytes()) for p in folder.glob('*.json')}
    doc = dict(protocol=PROTOCOL,parent_card=PARENT,gates=gates,inputs=rows,calls=calls)
    report = summary(doc)
    write(HERE/'decisions.json',doc)
    write(HERE/'card.json',report)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',nargs=2,type=Path,metavar=('PRIVATE_PACKETS','RECEIPT_FOLDER'))
    args = ap.parse_args()
    if args.export:
        export(*args.export)
    ledger = (HERE/'decisions.json').read_bytes().replace(b'\r\n',b'\n')
    card = summary(json.loads(ledger))
    need(encode(card)+b'\n' == (HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'), 'card drift')
    print(sha(ledger),card['model_calls'],'new decisions;',card['physical_trials_added'],'new physical trials')
    for name,panel_data in card['panels']['combined'].items():
        print(name, {k:v for k,v in panel_data.items() if k!='cases'})
