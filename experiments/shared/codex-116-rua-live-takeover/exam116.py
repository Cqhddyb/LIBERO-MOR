"""Run the live takeover protocol with two data-only peers and a separate policy process."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

import peer116 as sim
from peer116 import HERE, PLAN, control, encode, live, need, sha, wire
import infer116 as model
from online import KEYS, STEPS, host, ipc, write
import card as parent


def pin_file(path):
    return sha(path.read_bytes().replace(b'\r\n',b'\n'))


def roster():
    return dict(**sim.HELLO, source=model.sources(),worker=pin_file(HERE/'worker116.py'),
                policy=sim.PIN,limits=list(model.LIMITS),prompt=wire.instructions_pin(),
                jobs=[dict(key=c.key,interface=c.interface,init=c.init,goal=c.goal,switch=c.switch,fault=c.fault)
                      for c in PLAN])


def checked():
    raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n',b'\n')
    need(raw==encode(roster())+b'\n' and len(set(sim.HELLO['keys']))==32,'roster changed')
    return sha(raw)


def verify_call(call,k,query,text,mode):
    r = call['reply']
    need(set(call)=={'reply','syntax','prompt','input_tokens'} and call['prompt']==sha(text.encode())
         and type(call['input_tokens']) is int and call['input_tokens']>0, 'prompt or input shape')
    need(set(r)=={'query','choice','tokens','ms','response','vector'} and r['query']==query and
         all(re.fullmatch('[0-9a-f]{64}',r[x]) for x in ('response','query')) and type(r['tokens']) is int
         and 0<r['tokens']<=model.LIMITS[k] and type(r['ms']) is float and math.isfinite(r['ms']) and r['ms']>0
         and r['choice'] in (*wire.OPTIONS[k],'INVALID'), 'wrong answer or metering')
    if k==2 and r['choice']!='INVALID':
        need(encode(control.decode(call['syntax'],mode))==encode([r['choice'],r['vector']]),'command substituted')
    else:
        need(r['vector'] is None and call['syntax'] is None, 'unexpected direct values')


def verify_gate(g):
    checks = g['checks']
    need(set(checks)==set(control.FORMATS) and g==dict(pin=sim.PIN,torch='2.11.0+cu128',transformers='4.57.6',
         device='cpu',threads=8,dtype='bfloat16',decoder='greedy_sdpa',warmups=2,checks=checks,
         limits=list(model.LIMITS),prompts=wire.instructions_pin(),code=model.sources()),'wrong inference profile')
    for interface,pair in checks.items():
        k,q,mode,text,_ = model.unpack(model.pack(wire.synthetic(2),interface))
        need(len(pair)==2, 'missing synthetic check')
        for call in pair:
            verify_call(call,k,q,text,mode)
        need(all(pair[0]['reply'][x]==pair[1]['reply'][x] for x in ('choice','response','tokens','vector')),
             'unstable synthetic check')


@contextmanager
def peer(argv, *, inference):
    need(type(argv) is list and argv and all(type(x) is str for x in argv),'trusted argv required')
    limit = 16384 if inference else 526000
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def exchange(request=None):
            if request is not None:
                payload = request if inference else encode(request)
                need(len(payload)<530000 and b'\n' not in payload,'unexpected message')
                proc.stdin.write(payload+b'\n')
                proc.stdin.flush()
            line = pool.submit(proc.stdout.readline,limit+1).result(timeout=300)
            need(line.endswith(b'\n') and len(line)<=limit,'missing peer reply')
            obj = json.loads(line)
            need(line==encode(obj)+b'\n','unexpected encoding')
            return obj if inference else line[:-1]
        try:
            hello = exchange()
            if inference:
                verify_gate(hello)
            else:
                need(hello==encode(sim.HELLO),'wrong physics roster')
            yield hello,exchange
            if not inference:
                proc.stdin.write(b'"end"\n')
            proc.stdin.close()
            need(proc.wait(timeout=45)==0, 'unclean peer exit')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def session(index,exchange,infer):
    case = PLAN[index]
    packets,queries,bases = [],[],[]

    def read(frame,keys):
        need(keys==KEYS and frame==len(queries)==len(bases) and frame<=3,'invalid read')
        if not packets:
            packets.append(exchange(index))
        packet = packets[frame]
        stage,_,rgb = wire.unpack(packet)
        meta = json.loads(packet)['meta']
        need(stage==frame and meta==case.meta([q['reply']['choice'] for q in queries],meta['opening']),
             'unauthorized metadata or wrong history')
        obs = dict(zip(keys,[rgb[0],rgb[1],meta]))
        bases.append(host._reference('obs',dict(frame=frame,keys=list(keys),values=host._snapshot_id(obs))))
        return obs

    def gateway(method,options,images):
        need(method=='api.model.call' and len(bases)==len(queries)+1 and len(images)==2 and set(options)=={'meta'},
             'unexpected policy request')
        views = []
        for data in images:
            with Image.open(BytesIO(data)) as image:
                need(image.mode=='RGB' and image.size==(256,256) and image.format=='PNG','wrong camera')
                views.append(np.array(image))
        packet = wire.pack(options['meta'],np.stack(views))
        need(packet==packets[-1],'not the actual public input')
        result = infer(model.pack(packet,case.interface))
        verify_call(result,len(queries),sha(packet),model.prompt(options['meta'],case.interface),case.interface)
        queries.append(result)
        return dict(result=result['reply'],tokens=result['input_tokens']+result['reply']['tokens'])

    def execute(payload,steps):
        k = len(packets)-1
        need(k<3 and len(queries)==len(packets) and steps==STEPS[k],'wrong schedule')
        reply = queries[k]['reply']
        expected = dict(decision=reply['choice'],ref=bases[k],direct=reply['vector'])
        need(encode(payload)==encode(expected),'wrong command or reference')
        packets.append(exchange(reply))
        need(wire.unpack(packets[-1])[0]==k+1,'missing next observation')
        return steps

    with TemporaryDirectory() as tmp:
        root = ipc.external.synthetic_policy_root(Path(tmp)/'local')
        (root/'policy.py').write_bytes((HERE/'worker116.py').read_bytes().replace(b'\r\n',b'\n'))
        receipt = ipc.run_external_policy(policy_root=root,policy_id='atlas-live-takeover',phase='exam',seed=0,
            available_keys=KEYS,step_budget=280,observation_provider=read,action_executor=execute,
            model_provider=gateway,independent_check_passed=False,timeout_s=600,
            task=dict(suite='atlas-table',task_id=0,seed_index=0,init_state_id=case.init,sealed_holdout_touched=False))
    need(len(queries)==4 and receipt['transport']['worker_returncode']==0, 'unsettled policy')
    # No terminal evidence reaches the policy, even if the declaration is invalid.
    result = json.loads(exchange(queries[3]['reply']))
    return dict(**result,trace=receipt['trace'],manifest=receipt['manifest'],queries=queries,bases=bases)


def validate(i,item):
    case,row,trace = PLAN[i],item['row'],item['trace']
    p,o = row['physical'],row['online']
    words = live.words(row)
    ds = o['decisions']
    need(len(ds)==4 and row==dict(key=case.key,init=case.init,goal=case.goal,switch=case.switch,fault=case.fault,
         online=o,physical=p,replay=sha(encode(p))), 'wrong trial or replay')
    direct = sim.validate_route(case,item)
    core = {k:p[k] for k in ('process','endpoint','motion','commands','states')}
    core['prefix'] = p['prefixes']['140']
    live.pc.check_row(case.init,case.goal,dict(key=case.key,init=case.init,goal=case.goal,receipts=o['receipts'],
                      physical=core,replay=sha(encode(core))),lambda _:case.key)
    initial = live.visual.load_receipt()[case.init]['views']
    need(ds[0]['rgb']==[initial[k]['fields']['color'] for k in live.sensor.CAMERAS], 'wrong initial rendering')
    need(set(p['prefixes'])=={'140','220','240'} and all(len(v)==2 and all(re.fullmatch('[0-9a-f]{64}',x)
         for x in v) for v in p['prefixes'].values()), 'invalid prefix')
    attempted = 'INVALID' not in words[:2]
    fired = case.fault and attempted
    grip = -1 if words[0]=='INVALID' else 1
    after = grip if not attempted or fired else -1
    need(p['changed']==(list(range(221,241)) if fired else []) and (p['requested']!=p['commands'])==fired
         and p['grip_blocks']==[-1]*4+[grip]*7+[after]+[-1 if direct else after]*2, 'wrong actuator history')
    target = live.bank.inst(case.trial.scene.assignments(case.goal)[0][0])
    need(p['target_mask'] in (0,1,2,3) and (p['target_mask']==3)==(target in p['held']) and
         set(p['held'])<=set(map(live.bank.inst,case.trial.scene.objects)), 'contact audit')
    ipc.external.validate_trace(trace,manifest=item['manifest'])
    need(trace['phase']=='exam' and trace['available_keys']==list(KEYS) and trace['seed']==0 and
         not trace['independent_check']['passed'] and not trace['autonomous_success'] and
         item['manifest']['surface_manifest']['files']['policy.py']==pin_file(HERE/'worker116.py'), 'policy/scoring')
    events = trace['events']
    end = 'done' if words[3]=='DONE' else 'give_up'
    need([e['op'] for e in events]==['read','action','request.status']*3+['read',end] and trace['declaration']==end
         and events[-1]['declaration_source']==('adapter' if words[3]=='INVALID' else 'agent'), 'declaration mismatch')
    usage = trace['model_usage']['by_source']
    meters = usage['gateway']
    need(not usage['policy'] and len(meters)==len(item['queries'])==len(item['bases'])==4 and
         trace['timing']['simulation_steps']==280 and math.isclose(trace['timing']['inference_wait_ms'],
         sum(m['latency_ms'] for m in meters)), 'usage missing or duplicated')
    for k,(q,m,d) in enumerate(zip(item['queries'],meters,ds,strict=True)):
        text = model.prompt(case.meta(words[:k],d['opening']),case.interface)
        verify_call(q,k,d['reply']['query'],text,case.interface)
        need(not d['reused'] and q['reply']==d['reply'] and events[3*k]['observation_ref']==item['bases'][k]
             and m['method']=='api.model.call' and m['response_sha256']==ipc.digest(q['reply'])
             and m['tokens']==q['input_tokens']+q['reply']['tokens'] and len(d['rgb'])==2 and
             all(re.fullmatch('[0-9a-f]{64}',s) for s in d['rgb']) and d['wait_ns']/1e6>=m['latency_ms']>=q['reply']['ms'],
             'unbound model receipt')
        if k<3:
            act,status = events[3*k+1:3*k+3]
            need(act['charged_steps']==act['requested_steps']==act['executed_steps']==status['executed_steps']==STEPS[k]
                 and status['execution_state']=='executed' and act['budget_before']==280-live.TICKS[k]
                 and act['budget_after']==280-live.TICKS[k+1], 'budget or execution mismatch')
    full = o['clock']['full']
    need(full['ticks']==280 and abs(full['sim_s']-14.)<1e-6 and full['complete_calls']==3 and
         full['request_union_s']==full['request_sum_s']==full['blocked_s']==sum(d['wait_ns'] for d in ds[:3])/1e9 and
         full['wall_s']>full['blocked_s'] and full['wall_minus_sim_s']==full['wall_s']-full['sim_s'] and
         full['inflight_calls']==0 and o['post_ns']>ds[3]['wait_ns'], 'clock mismatch')
    return row


def paired(records):
    need(len(records)==4,'incomplete crossed pair')
    groups = {mode:[item['row'] for item in records if item['control']['interface']==mode] for mode in control.FORMATS}
    for group in groups.values():
        need(len(group)==2 and live.paired(group,1,220)['matched']==1,'normal/fault prefix mismatch')
    for a,b in zip(*groups.values(),strict=True):
        need(all(a[k]==b[k] for k in ('goal','init','switch','fault')) and
             all(a['physical'][k]==b['physical'][k] for k in ('prefixes','target_mask','held','changed')),
             'different pre-decision physics')
        for u,v in zip(a['online']['decisions'][:3],b['online']['decisions'][:3],strict=True):
            need(u['reply']['query']==v['reply']['query'] and u['rgb']==v['rgb'] and u['opening']==v['opening'],
                 'different recovery inputs')
        if live.words(a)[:3]==live.words(b)[:3]:
            need(a['physical']==b['physical'] and a['online']['decisions'][3]['reply']['query']==
                 b['online']['decisions'][3]['reply']['query'],'equal choices produced unlike ends')
    return groups


def run(out,model_command,physics_command,stop):
    checked()
    out.mkdir(exist_ok=True,parents=True)
    need(not list(out.glob('*.pending')), 'unsettled attempt; investigate before continuing')
    records = []
    for i,path in enumerate(sorted(out.glob('*.json'))):
        need(path.name==f'{i:02d}.json', 'noncontiguous execution')
        record = json.loads(path.read_bytes())
        gate = json.loads((out/(record['gate']+'.gate')).read_bytes())
        verify_gate(gate)
        need(sha(encode(gate))==record['gate'],'wrong gate')
        validate(i,record)
        records.append(record)
        if len(records)%4==0:
            paired(records[-4:])
    if len(records)>=stop:
        return
    need(stop==4 or (stop==32 and len(records)>=4), 'pilot required first')
    with peer(model_command,inference=True) as (gate,infer), peer(physics_command,inference=False) as (_,exchange):
        key = sha(encode(gate))
        write(out/(key+'.gate'),gate)
        for i in range(len(records),stop):
            pending = out/f'{i:02d}.pending'
            write(pending,dict(key=PLAN[i].key,gate=key))
            item = dict(gate=key,**session(i,exchange,infer))
            validate(i,item)
            write(out/f'{i:02d}.json',item)
            records.append(item)
            if len(records)%4==0:
                paired(records[-4:])
            pending.unlink()
            print('verified',i+1,'of',stop,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('--stop',type=int,choices=(4,32),default=4)
    ap.add_argument('--model',required=True,help='trusted argv as JSON')
    ap.add_argument('--physics',required=True,help='trusted argv as JSON')
    args = ap.parse_args()
    run(args.out,json.loads(args.model),json.loads(args.physics),args.stop)
