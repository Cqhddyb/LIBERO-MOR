"""Follow only unseen paths after a cached first decision. No new online policy scores."""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-133-rua-pick-word-cross'))
import card133 as cross
import exam133 as e
from exam133 import MODES, encode, host, live, need, room, sha, skill, source, wire, write
import vla_diag_rua_continuations as paths

VERSION = 'rua-first-view-134-v1'
PRIOR = 'c80dcc17a4b659ce0985485cafbf836698e83e4ebacfd8bf7d1c8f4c7745da13'


@lru_cache(maxsize=1)
def parents():
    need(cross.check()['ledger']==PRIOR,'wrong pickup evidence')
    doc,_ = e.locked()
    old,records = source.checked_data()
    need(old['ledger']==e.PRIOR,'wrong online baseline')
    answers = {k:v[0][1] for k,v in e.parents()[1].items()}
    answers.update({r['key']:r['call'] for r in skill.read(e.HERE/'answers.json')['records']})
    cells = {(c['init'],c['item'],c['dest'],c['mode']):c['id'] for c in doc['cells']}
    table = {}
    for r in records:
        for d,q in zip(r['row']['online']['decisions'],r['queries'],strict=True):
            key = e.identity(d['rgb'],q['prompt'])
            need(e.stable(table.setdefault(key,q))==e.stable(q),'ambiguous original response')
    return doc,records,cells,answers,table


def roster():
    doc,records,cells,answers,_ = parents()
    inputs,conditions = [],[]
    for case,r in zip(room.PLAN,records,strict=True):
        ids = {m:cells[case.init,case.item,case.initial,m] for m in MODES}
        need(case.key==r['row']['key'] and e.stable(r['queries'][0])==e.stable(answers[ids['both']]),
             'unmatched original order or response')
        inputs.append(ids)
        conditions.append((case.key,{m:answers[k]['reply']['choice'] for m,k in ids.items()}))
    panel,missing = paths.plan(MODES,conditions)
    def key(p):
        return p.parent if panel[p.parent]['both']==p else sha(encode([VERSION,p.parent,p.choice]))
    schedule,jobs = [],[]
    for i,(parent,sub) in enumerate(panel.items()):
        schedule.append(dict(index=i,parent=parent,inputs=inputs[i],paths={m:key(p) for m,p in sub.items()}))
        for p in dict.fromkeys(sub.values()):
            if p in missing:
                jobs.append(dict(index=i,key=key(p),choice=p.choice,modes=missing[p],
                                 sources=[inputs[i][m] for m in missing[p]]))
    need(len({p for s in schedule for p in s['paths'].values()})==len(panel)+len(jobs) and
         [j['index'] for j in jobs]==[i+s for i in (8,16,24) for s in range(4)],'unexpected path coverage')
    return dict(version=VERSION,baseline=e.PRIOR,cross=PRIOR,synthetic=doc['synthetic'],schedule=schedule,jobs=jobs)


def locked():
    doc = roster()
    need(encode(doc)+b'\n'==skill.raw(HERE/'freeze.json'),'unregistered paths')
    return doc


def action(query,basis,word,vector):
    # This is an action acknowledgment, NOT a model reply. Query binds the actual
    # physical frame. The model input IDs in basis can be different (first frame).
    return dict(query=query,basis=basis,choice=word,vector=vector)


def check_call(case,stage,history,d,q):
    text = host.model.prompt(case.meta(history,d['opening']),case.interface)
    host.verify_call(q,stage,d['reply']['query'],text,case.interface)
    key = e.identity(d['rgb'],q['prompt'])
    a = q['reply']
    need(d['reply']==action(a['query'],[key],a['choice'],a['vector']),'action differs from bound observation')
    return key


def validate(job,item,cache):
    need(set(item)=={'key','row','control','calls','gate'} and job['key']==item['key'],'wrong path')
    i = job['index']
    case = room.PLAN[i]
    row = item['row']
    p,o = row['physical'],row['online']
    ds = o['decisions']
    need(row==dict(key=case.key,init=case.init,goal=case.goal,switch=case.switch,fault=case.fault,
                   physical=p,online=o,replay=sha(encode(p))) and len(ds)==4 and len(item['calls'])==3,
         'goal, replay or observation count drift')
    initial = parents()[1][i]['row']['online']['decisions'][0]
    need(ds[0]['rgb']==initial['rgb'] and ds[0]['opening']==initial['opening'] and
         ds[0]['reply']==action(initial['reply']['query'],job['sources'],job['choice'],None),'wrong first action')
    words = live.words(row)
    for stage,(d,record) in enumerate(zip(ds[1:],item['calls'],strict=True),1):
        need(len(d['rgb'])==2 and all(re.fullmatch('[0-9a-f]{64}',x) for x in d['rgb']), 'bad image evidence')
        key = record['input']
        if key in cache:
            need(record==dict(input=key),'same input was reissued')
            q = cache[key]
        else:
            need(set(record)=={'input','fresh'},'unbacked cache hit')
            q = record['fresh']
        need(check_call(case,stage,words[:stage],d,q)==key,'wrong history or sensor input')
        cache[key] = q
    direct = room.sim.validate_route(case,item)
    core = {k:p[k] for k in ('process','endpoint','motion','commands','states')}
    core['prefix'] = p['prefixes']['140']
    live.pc.check_row(case.init,case.goal,dict(key=case.key,init=case.init,goal=case.goal,receipts=o['receipts'],
                      physical=core,replay=sha(encode(core))),lambda _:case.key)
    need(set(p['prefixes'])=={'140','220','240'} and all(len(v)==2 and all(re.fullmatch('[0-9a-f]{64}',x)
         for x in v) for v in p['prefixes'].values()),'prefix evidence')
    fired = case.fault and 'INVALID' not in words[:2]
    grip = -1 if words[0]=='INVALID' else 1
    after = grip if 'INVALID' in words[:2] or fired else -1
    need(p['changed']==(list(range(221,241)) if fired else []) and (p['requested']!=p['commands'])==fired
         and p['grip_blocks']==[-1]*4+[grip]*7+[after]+[-1 if direct else after]*2, 'actuator history')
    target = live.bank.inst(case.trial.scene.assignments(case.goal)[0][0])
    need(p['target_mask'] in (0,1,2,3) and (p['target_mask']==3)==(target in p['held']) and
         set(p['held'])<=set(map(live.bank.inst,case.trial.scene.objects)),'contact audit')
    need(o['clock']['full']['ticks']==280 and abs(o['clock']['full']['sim_s']-14.)<1e-7,'control budget')
    if words[0]!='INVALID':
        pick = 'ab'[wire.OPTIONS[0].index(words[0])]
        need(p['prefixes']['140']==room.FIXED[case.init,pick+'p']['physical']['prefix'],'wrong pickup prefix')
    if not case.fault and 'INVALID' not in words[:2] and words[2]=='RETRACT':
        fixed = room.FIXED[case.init,pick+'pr'[wire.OPTIONS[1].index(words[1])]]['physical']
        need(all(fixed[k]==p[k] for k in ('commands','states')),'different selected skill motion')
    return row


def session(job,exchange,infer,cache):
    i = job['index']
    case = room.PLAN[i]
    packet = exchange(i)
    history,calls,trace = [],[],[]
    seen = cache.copy()
    for stage in range(4):
        k,_,rgb = wire.unpack(packet)
        meta = json.loads(packet)['meta']
        need(stage==k and meta==case.meta(history,meta['opening']),'unexpected packet or history')
        views = live.rgb_pins(rgb)
        request = sha(packet)
        if not stage:
            old = parents()[1][i]['row']['online']['decisions'][0]
            need(request==old['reply']['query'] and views==old['rgb'],'not the original start')
            command = action(request,job['sources'],job['choice'],None)
        else:
            text = host.model.prompt(meta,case.interface)
            key = e.identity(views,sha(text.encode()))
            record = dict(input=key)
            if key not in seen:
                record['fresh'] = seen[key] = infer(host.model.pack(packet,case.interface))
            q = seen[key]
            host.verify_call(q,stage,request,text,case.interface)
            calls.append(record)
            command = action(request,[key],q['reply']['choice'],q['reply']['vector'])
        history.append(command['choice'])
        trace.append((views,meta['opening'],command))
        packet = exchange(command)
    item = json.loads(packet)
    need(trace==[(d['rgb'],d['opening'],d['reply']) for d in item['row']['online']['decisions']],
         'physics did not execute acknowledged action')
    return dict(key=job['key'],calls=calls,**item)


def audit(doc,records,gates):
    cache = parents()[-1].copy()
    need(len(records)<=len(doc['jobs']) and set(gates)=={r['gate'] for r in records},'unexpected session')
    for pin,gate in gates.items():
        need(sha(encode(gate))==pin and e.synthetic(gate)==doc['synthetic'],'different inference profile')
    for n,item in enumerate(records):
        need(item['gate']==records[0 if n<4 else 4]['gate'],'session boundary drift')
        validate(doc['jobs'][n],item,cache)
        if n%4==3:
            host.prefix_checks(records[n-3:n+1])
    return cache


def load(out,doc):
    need(not list(out.glob('*.pending')),'unresolved dispatch; do not retry')
    records,gates = [],{}
    for n,f in enumerate(sorted(out.glob('*.json'))):
        need(f.name==f'{n:02d}.json','noncontiguous records')
        item = skill.read(f)
        pin = item['gate']
        need(re.fullmatch('[a-f0-9]{64}',pin),'wrong gate')
        gates[pin] = skill.read(out/(pin+'.gate'))
        records.append(item)
    cache = audit(doc,records,gates)
    return dict(roster=sha(encode(doc)+b'\n'),records=records,gates=gates),cache


def run(out,argv,commands,stop,pilot=None):
    doc = locked()
    out.mkdir(exist_ok=True,parents=True)
    log,cache = load(out,doc)
    records = log['records']
    start = len(records)
    need((start,stop) in ((0,4),(4,len(doc['jobs']))) and len(commands)==(stop-start)//4,'invalid range')
    if start:
        need(sha(encode(records))==pilot,'wrong pilot')
    with host.old.peer(argv,inference=True) as (gate,infer):
        need(e.synthetic(gate)==doc['synthetic'],'different inference profile')
        pin = sha(encode(gate))
        write(out/(pin+'.gate'),gate)
        for n,command in zip(range(start,stop,4),commands,strict=True):
            i = doc['jobs'][n]['index']
            with host.physics(command,i,i+4) as exchange:
                for j in range(n,n+4):
                    job = doc['jobs'][j]
                    lock = out/f'{j:02d}.pending'
                    write(lock,dict(key=job['key'],gate=pin))
                    item = dict(gate=pin,**session(job,exchange,infer,cache))
                    validate(job,item,cache)
                    write(out/f'{j:02d}.json',item)
                    records.append(item)
                    if j%4==3:
                        host.prefix_checks(records[-4:])
                    lock.unlink()
                    print('checked',j+1,'paths',len(cache)-len(parents()[-1]),'new inputs',flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--out',type=Path)
    ap.add_argument('--model',help='trusted argv in JSON')
    ap.add_argument('--physics',help='list of trusted argv, one per quartet')
    ap.add_argument('--stop',type=int,choices=(4,12))
    ap.add_argument('--pilot')
    args = ap.parse_args()
    if args.freeze:
        write(HERE/'freeze.json',roster())
    if args.stop:
        run(args.out,json.loads(args.model),json.loads(args.physics),args.stop,args.pilot)
    spec = locked()
    print('paths',len(spec['jobs']),'roster',sha(encode(spec)+b'\n'))
