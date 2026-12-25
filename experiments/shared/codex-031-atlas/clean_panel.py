"""AT08g: fill the 16 missing clean cells. Refuse overlap with any of the 15 AT08f calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import policy_smoke as smoke
from bank_audit import HERE, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import vla_diag_atlas_breadth as breadth

PROTOCOL='AT08g-clean-layout-panel-v1'
SMOKE='d6c7ce1193b13310c2957355cbcd82d0e20cb6a2bac6da42eb3d2aaaf3051b15'
IDENTITY=dict(policy=smoke.WEIGHT,adapter=smoke.ADAPTER,reset_seed=60500)


def schedule():
    raw=(HERE/'policy_smoke.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==SMOKE, 'unexpected previous receipt')
    old=json.loads(raw)
    need(smoke.report(old['rows'])==old, 'bad AT08f')
    known={r['key']:r for r in old['rows']}
    lock=smoke.lock()
    plan=dict(schema=breadth.VERSION,layer='linux-at08e-smol-dev',budget=smoke.BUDGET,items=[])
    used={}; fresh=[]; all_keys=[]
    for i in range(5):
        for k,t in enumerate(smoke.jobs(i)):
            if t.condition!='clean':
                continue
            key=smoke.key(t)
            all_keys.append(key)
            meta=breadth.item(t.scene_id,t.init,t.goal,lock['cpu'][t.init][0]['end'])
            plan['items'].append(meta)
            need((key in known)==(i==1), 'incorrect prior overlap')
            if key in known:
                smoke.check(t,known[key])
                used[key]=known[key]
            else:
                fresh.append((i,k,key))
    pin=breadth.digest(plan)
    need(len(breadth.index(plan,pin))==len(set(all_keys))==20 and len(used)==4 and len(fresh)==16,'coverage')
    need(set(known)&set(all_keys)==set(used)=={r['key'] for r in old['rows'] if r['condition']=='clean'},'prior mismatch')
    spec=dict(protocol=PROTOCOL,source_sha256=SMOKE,camera_sha256=smoke.CAMERA,identity=IDENTITY,
              plan=plan,plan_sha256=pin,reused=list(used),new=[key for _,_,key in fresh])
    return spec,used,fresh


def inputs():
    spec,used,fresh=schedule()
    need((HERE/'clean_schedule.json').read_bytes().replace(b'\r\n',b'\n')==encode(spec)+b'\n', 'roster drift')
    return spec,used,fresh


def report(spec,used,fresh,rows):
    merged=dict(used)
    for (i,k,key),row in zip(fresh,rows,strict=True):
        need(key not in merged and key==row['key'],'unplanned or duplicate')
        smoke.check(smoke.jobs(i)[k],row)
        merged[key]=row
    def counts(items):
        terms=[e['result']['physical']['process']['terminal'] for e in items]
        return dict(n=len(terms),touch=sum(t['touch_first'] is not None for t in terms),
                    grasp=sum(t['grasp_first'] is not None for t in terms),strict=sum(t['strict'] for t in terms))
    envelopes=[]
    for m in spec['plan']['items']:
        t=smoke.Trial(m['scene_id'],m['init'],m['goal'])
        envelopes.append(dict(request_id=m['request_id'],handover=m['handover'],result=merged[smoke.key(t)]))
    data=dict(plan_sha256=spec['plan_sha256'],identity=spec['identity'],rows=envelopes)
    card=breadth.score(spec['plan'],spec['plan_sha256'],data)
    need(card['complete'],'cannot release an incomplete panel')
    by={}
    for m,e in zip(spec['plan']['items'],envelopes,strict=True):
        target,receiver=smoke.SCENE.assignments(m['goal'])[0]
        for group in ('all','object:'+target,'receiver:'+receiver,'layout:'+str(m['init'])):
            by.setdefault(group,[]).append(e)
    return dict(protocol=PROTOCOL,plan_sha256=spec['plan_sha256'],new_rows=rows,
                card=card,funnel={k:counts(v) for k,v in by.items()})


def run(args):
    spec,used,fresh=inputs()
    root=args.run.resolve()
    root.mkdir(parents=True,exist_ok=False)
    need(configure(root)==prior()['stack'],'simulator mismatch')
    save(root/'plan.json',spec)
    adapter=HERE.parent/'codex-030-benchmark-execution'/'smolvla_external.py'
    need(sha(adapter.read_bytes())==smoke.ADAPTER,'unverified policy')
    new=[]
    with smoke.exclusive_device(args.gpu) as egl,smoke.policy_worker(adapter,args.worker_python,args.dependencies) as client:
        need(client.info['interface']==smoke.INTERFACE,'contract mismatch')
        client.smoke_check()
        print('WARMUP VERIFIED; prior four clean cells excluded',flush=True)
        for i,k,key in fresh:
            need(key not in used and key==smoke.key(smoke.jobs(i)[k]),'unexpected dispatch')
            new.append(smoke.run_one(root,k,client,egl,init=i))
    result=report(spec,used,fresh,new)
    save(root/'clean_panel.json',result)
    print('Verified 16 new and 4 reused clean requests')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',type=Path)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--run',type=Path)
    parser.add_argument('--gpu',type=int)
    parser.add_argument('--worker-python',type=Path)
    parser.add_argument('--dependencies',type=Path)
    a=parser.parse_args()
    if a.freeze:
        spec,_,_=schedule()
        save(a.freeze,spec)
        print(spec['plan_sha256'],len(spec['new']),len(spec['reused']))
    elif a.verify:
        raw=a.verify.read_bytes().replace(b'\r\n',b'\n')
        result=report(*inputs(),json.loads(raw)['new_rows'])
        need(encode(result)+b'\n'==raw,'public summary drift')
        print(sha(raw),result['funnel'])
    else:
        run(a)
