"""Bind revision questions to actual model calls before interpreting supervisor choices."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-216-rua-revise-slide'))
import card216 as physical
from card216 import encode, need, read, save, sha
import vla_diag_rua_updates as api
from vla_diag_rua_updates import pin
import infer217 as worker
from infer217 import MODELS
from card205 import validate

PARTS = ('pilot','rest')
SOURCE = 'd5910a19f13225a9397481c5a3f8e29e47ef2a05c649293b09469b9b6f2e0472'


def build():
    need(physical.locked()==SOURCE,'changed initial requests')
    plans = {part:api.panel(part) for part in PARTS}
    cells = [x for p in plans.values() for x in p['cells']]
    need(len(cells)==len({r['key'] for r in cells})==96 and
         {pin(x) for x in cells}=={pin(x) for x in api.panel()['cells']},'different trial grid')
    return dict(source=SOURCE,workers={m:worker.profile(m) for m in MODELS},
                inputs={k:pin(p) for k,p in plans.items()},full=pin(api.panel()),
                keys={k:[x['key'] for x in p['cells']] for k,p in plans.items()})


def locked():
    spec = read(HERE/'plan.json')
    need(encode(spec)==encode(build()),'worker or prompt drift')
    return spec


def verify(model,part,doc):
    spec = locked()
    need(part in PARTS and model in MODELS and set(doc)=={'spec','gate','answers','calls'} and
         doc['spec']==pin(spec),'wrong worker assignment')
    gate = doc['gate']
    need(set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(spec['workers'][model]) and
         type(gate['checks']) is list and len(gate['checks'])==4,'invalid worker or controls')
    checks = [validate(x,dict(prompt=sha(worker.backend.CALIBRATION.encode()))) for x in gate['checks']]
    need(checks[2]==checks[3],'unstable checks')
    rows = api.decisions(api.panel(part),doc['answers'])
    need(type(doc['calls']) is list and len(doc['calls'])==len(rows),'incomplete call log')
    for q,r,c in zip(rows,doc['answers']['rows'],doc['calls'],strict=True):
        validate(c,dict(prompt=q['key']))
        raw = c['decoded'].strip().upper()
        need(c['local_ns']<=r['wait_ns'] and r['answer']==(raw if raw in ('A','B') else 'INVALID'),
             'different answer or clock boundary')
    return rows,pin(checks[2])


def seal(model,part,directory):
    answers = read(directory/'answers.json')
    need(read(directory/'reservation.json')==dict(plan=answers['plan']),'reservation missing')
    for i,r in enumerate(answers['rows']):
        need(encode(read(directory/f'{i:03}.json'))==encode(r) and
             read(directory/f'{i:03}.sent')=={k:r[k] for k in ('index','question','plan')},'ticket mismatch')
    lines = (directory/'calls.jsonl').read_bytes().splitlines(keepends=True)
    calls = [json.loads(s,object_pairs_hook=api.wire.strict_object) for s in lines]
    need(all(encode(x)+b'\n'==s for x,s in zip(calls,lines,strict=True)),'noncanonical call')
    result = dict(spec=pin(locked()),gate=read(directory/'gate.json'),answers=answers,calls=calls)
    verify(model,part,result)
    return result


def recount(pilot,rest=None):
    parts = {'pilot':pilot}
    if rest is not None:
        parts['rest'] = rest
    need(all(set(v)==set(MODELS) for v in parts.values()),'missing model')
    results = {}
    for m in MODELS:
        rows,calls,answers,checks = [],[],[],set()
        for part,docs in parts.items():
            doc = docs[m]
            x,digest = verify(m,part,doc)
            checks.add(digest)
            rows.extend(x)
            calls.extend(doc['calls'])
            answers.extend(doc['answers']['rows'])
        need(len(checks)==1 and len({x['encoded'] for x in calls})==len(rows),'control or encoding collision')
        results[m] = dict(**api.summarize(rows),calibration=checks.pop(),setup_generations=4*len(parts),
            local_ns=sum(c['local_ns'] for c in calls),wait_ns=sum(r['wait_ns'] for r in answers),
            output_tokens=sum(len(c['output']) for c in calls),input_tokens=sum(c['input_tokens'] for c in calls))
    return dict(plan=pin(locked()),bindings={k:pin(v) for k,v in parts.items()},physical_episodes=0,models=results)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--pilot',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',build())
        print(pin(locked()))
    else:
        report = recount(read(HERE/'pilot.json'),None if args.pilot else read(HERE/'rest.json'))
        print(pin(report))
        for m,r in report['models'].items():
            print(m,r)
