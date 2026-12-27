"""Tray coordinator. The simulator and the public API use different receiver vocabularies."""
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

import physics176 as room
from physics176 import HERE, PLAN, encode, live, need, sha, sim, skill, wire
import exam116 as old
from exam116 import KEYS, STEPS, host, ipc, pin_file, write
import infer176 as model

WORKER = old.HERE/'worker116.py'


def roster():
    need(old.checked() == 'df4eeba5c6ca5a9cc7965a408f1b727dfec37413089d825ce2e2c04c4ca18223'
         and wire.instructions_pin() == live.PROMPTS, 'drifting parent protocol')
    need(model.sources()['infer176.py']==room.MODEL,'different policy implementation')
    jobs = [dict(room=c.room,init=c.init,goal=c.goal,switch=c.switch,fault=c.fault,key=c.key,
                 control=room.FIXED[c.room,c.init,c.goal]['decision']['key']) for c in PLAN]
    need(len(set(room.HELLO['keys']))==len(PLAN)==80 and len({j['control'] for j in jobs})==40,
         'incomplete or duplicate panel')
    return dict(**room.HELLO,source=model.sources(),worker=pin_file(WORKER),policy=sim.PIN,
                limits=list(model.LIMITS),base_prompt=wire.instructions_pin(),jobs=jobs,
                physics=pin_file(HERE/'physics176.py'),rollout=pin_file(old.HERE/'peer116.py'),
                coordinator=pin_file(Path(__file__)))


def verify_gate(g):
    checks = g['checks']
    need(len(checks)==4 and g==dict(pin=sim.PIN,sources=model.sources(),torch='2.11.0+cu128',
         transformers='4.57.6',threads=8,device='cpu',dtype='bfloat16',decoder='greedy_sdpa',warmups=2,
         checks=checks,limits=list(model.LIMITS)),'wrong inference profile')
    for k,call in zip((1,2,1,2),checks,strict=True):
        raw = wire.synthetic(k)
        visible = model.packet(raw)
        model.verify(call,k,json.loads(visible)['meta'],live.rgb_pins(wire.unpack(raw)[2]),sha(raw))
        need(call['reply']['query']==sha(visible),'synthetic request mismatch')
    for a,b in zip(checks[:2],checks[2:],strict=True):
        need(dict(a['reply'],ms=0)==dict(b['reply'],ms=0) and a['input_tokens']==b['input_tokens'],
             'unstable synthetic check')


@contextmanager
def inference(argv):
    need(type(argv) is list and argv and all(type(x) is str for x in argv),'trusted argv required')
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def exchange(packet=None):
            if packet is not None:
                need(len(packet)<530000 and b'\n' not in packet,'unexpected message')
                proc.stdin.write(packet+b'\n')
                proc.stdin.flush()
            line = pool.submit(proc.stdout.readline,16385).result(timeout=300)
            need(line.endswith(b'\n') and len(line)<=16384,'missing model peer')
            obj = json.loads(line)
            need(line==encode(obj)+b'\n','unexpected encoding')
            return obj
        try:
            hello = exchange()
            verify_gate(hello)
            yield hello,exchange
            proc.stdin.close()
            need(proc.wait(timeout=45)==0,'unclean model exit')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def checked():
    data = skill.raw(HERE/'freeze.json')
    need(data == encode(roster())+b'\n', 'changed roster')
    return sha(data)


@contextmanager
def physics(argv,start,stop):
    need(type(argv) is list and argv and all(type(x) is str for x in argv), 'trusted argv required')
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        def exchange(request=None):
            if request is not None:
                data = encode(request)
                need(len(data) < 4096, 'unexpected message')
                process.stdin.write(data+b'\n')
                process.stdin.flush()
            line = pool.submit(process.stdout.readline,526001).result(timeout=300)
            need(line.endswith(b'\n') and len(line) <= 526000 and encode(json.loads(line))+b'\n' == line,
                 'missing or invalid response')
            return line[:-1]
        try:
            need(exchange() == encode(dict(**room.HELLO,start=start,stop=stop)), 'wrong physics session')
            yield exchange
            process.stdin.write(b'"end"\n')
            process.stdin.close()
            need(process.wait(timeout=45)==0, 'unclean physics exit')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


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
        need(stage==frame and meta==case.meta([model.internal(q['reply']['choice']) for q in queries],meta['opening']),
             'unauthorized metadata or wrong history')
        obs = dict(zip(keys,[rgb[0],rgb[1],model.visible(meta)]))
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
        raw = wire.pack(model.original(options['meta']),np.stack(views))
        need(raw==packets[-1],'not the actual public input')
        packet = model.packet(raw)
        if not queries:
            # Fail before sending an inference request if either initial image changed.
            initial = room.PROOF[case.room]['captures'][case.init]['views']
            need(live.rgb_pins(views) == [initial[n]['fields']['color'] for n in live.sensor.CAMERAS],
                 'unexpected initial sensor')
        result = infer(packet)
        model.verify(result,len(queries),options['meta'],live.rgb_pins(views),sha(raw))
        need(result['reply']['query']==sha(packet),'unbound visible model request')
        queries.append(result)
        return dict(result=result['reply'],tokens=result['input_tokens']+result['reply']['tokens'])

    def execute(payload,steps):
        k = len(packets)-1
        need(k<3 and len(queries)==len(packets) and steps==STEPS[k],'wrong schedule')
        reply = queries[k]['reply']
        expected = dict(decision=reply['choice'],ref=bases[k],direct=reply['vector'])
        need(encode(payload)==encode(expected),'wrong command or reference')
        packets.append(exchange(model.sim_reply(queries[k])))
        need(wire.unpack(packets[-1])[0]==k+1,'missing next observation')
        return steps

    with TemporaryDirectory() as tmp:
        root = ipc.external.synthetic_policy_root(Path(tmp)/'local')
        (root/'policy.py').write_bytes((WORKER).read_bytes().replace(b'\r\n',b'\n'))
        receipt = ipc.run_external_policy(policy_root=root,policy_id='atlas-tray-hybrid',phase='exam',seed=0,
            available_keys=KEYS,step_budget=280,observation_provider=read,action_executor=execute,
            model_provider=gateway,independent_check_passed=False,timeout_s=600,
            task=dict(suite='atlas-tray',task_id=0,seed_index=0,init_state_id=case.init,sealed_holdout_touched=False))
    need(len(queries)==4 and receipt['transport']['worker_returncode']==0, 'unsettled policy')
    # No terminal evidence reaches the policy, even if the declaration is invalid.
    result = json.loads(exchange(model.sim_reply(queries[3])))
    return dict(**result,trace=receipt['trace'],manifest=receipt['manifest'],queries=queries,bases=bases)


def validate(i,item):
    case,row,trace = PLAN[i],item['row'],item['trace']
    p,o = row['physical'],row['online']
    words = live.words(row)
    ds = o['decisions']
    need(set(p)=={'process','endpoint','motion','commands','states','requested','changed','target_mask',
                    'held','grip_blocks','prefixes'} and len(ds)==4 and row==dict(key=case.key,init=case.init,goal=case.goal,switch=case.switch,fault=case.fault,
         online=o,physical=p,replay=sha(encode(p))), 'wrong trial or replay')
    direct = sim.validate_route(case,item)
    core = {k:p[k] for k in ('process','endpoint','motion','commands','states')}
    core['prefix'] = p['prefixes']['140']
    live.pc.check_row(case.init,case.goal,dict(key=case.key,init=case.init,goal=case.goal,receipts=o['receipts'],
                      physical=core,replay=sha(encode(core))),lambda _:case.key)
    initial = room.PROOF[case.room]['captures'][case.init]['views']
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
         item['manifest']['surface_manifest']['files']['policy.py']==pin_file(WORKER), 'policy/scoring')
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
        meta = model.visible(case.meta(words[:k],d['opening']))
        model.verify(q,k,meta,d['rgb'],d['reply']['query'])
        need(not d['reused'] and model.sim_reply(q)==d['reply'] and events[3*k]['observation_ref']==item['bases'][k]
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
    need(item['room']==case.room and type(item['wall_ns']) is int and
         item['wall_ns']>=round(full['wall_s']*1e9)+o['post_ns'],'short wall interval or wrong room')
    room.motion.events(case.trial,row)
    if words[0]!='INVALID':
        pick = 'ab'[wire.OPTIONS[0].index(words[0])]
        fixed = room.FIXED[case.room,case.init,pick+'p']['motion']['physical']
        need(fixed['prefix']==p['prefixes']['140'],'selected pickup is not its fixed control')
    return row


def prefix_checks(records):
    rows = [r['row'] for r in records]
    need(len(rows)==4 and len({x['room'] for x in records})==1, 'incomplete crossed group')
    for a,b in ((0,1),(2,3),(0,2),(1,3)):
        x,y = rows[a],rows[b]
        need(x['init']==y['init'] and x['goal'][0]==y['goal'][0] and
             (x['switch'] != y['switch']) == (b-a==2) and (x['fault'] != y['fault']) == (b-a==1),
             'wrong paired condition')
    for offset,tick in ((1,220),(2,140)):
        need(live.paired(rows,offset,tick)['matched']==2, 'prefix gate failed')


def metered(out,i,gate,infer):
    """Persist intent before every model request, never resume an uncertain round."""
    calls = 0

    def invoke(packet):
        nonlocal calls
        k = json.loads(packet)['meta']['stage']
        need(k==calls and k in range(4),'wrong model round')
        name = f'{i:02d}-{k}'
        pending = out/(name+'.pending')
        settled = out/(name+'.settled')
        need(not settled.exists() and not pending.exists(),'duplicate model request')
        ticket = dict(key=PLAN[i].key,gate=gate,stage=k,query=sha(packet))
        write(pending,ticket)
        result = infer(packet)
        need(result['reply']['query']==ticket['query'],'misbound model reply')
        write(settled,dict(**ticket,answer=sha(encode(result))))
        pending.unlink()
        calls += 1
        return result
    return invoke


def load(out):
    need(not list(out.glob('*.pending')), 'unsettled request')
    records,gates = [],{}
    for i,path in enumerate(sorted(out.glob('*.json'))):
        need(i < len(PLAN) and path.name == f'{i:02d}.json', 'noncontiguous ledger')
        item = skill.read(path)
        key = item['gate']
        need(skill.read(out/f'{i:02d}.settled')==dict(key=PLAN[i].key,gate=key),'unsettled ticket')
        need(re.fullmatch('[0-9a-f]{64}',key),'invalid gate name')
        if key not in gates:
            gates[key] = skill.read(out/(key+'.gate'))
            verify_gate(gates[key])
            need(sha(encode(gates[key])) == key, 'gate changed')
        validate(i,item)
        for k,q in enumerate(item['queries']):
            need(skill.read(out/f'{i:02d}-{k}.settled')==dict(key=PLAN[i].key,gate=key,stage=k,
                 query=q['reply']['query'],answer=sha(encode(q))),'wrong model ticket')
        records.append(item)
        if len(records)%4 == 0:
            prefix_checks(records[-4:])
    need(len(list(out.glob('*.settled')))==5*len(records),'orphaned ticket')
    return dict(protocol=room.PROTOCOL,frozen=checked(),gates=gates,records=records)


def run(out, model_command, physics_command, stop, pilot=None):
    out.mkdir(parents=True,exist_ok=True)
    records = load(out)['records']
    start = len(records)
    need((start,stop) in room.RANGES, 'wrong execution range')
    if start:
        need(sha(encode(records)) == pilot, 'pilot mismatch')
    with inference(model_command) as (gate,infer), physics(physics_command,start,stop) as exchange:
        key = sha(encode(gate))
        write(out/(key+'.gate'),gate)
        for i in range(start,stop):
            pending = out/f'{i:02d}.pending'
            write(pending,dict(key=PLAN[i].key,gate=key))
            item = dict(gate=key,**session(i,exchange,metered(out,i,key,infer)))
            validate(i,item)
            write(out/f'{i:02d}.json',item)
            records.append(item)
            if len(records)%4==0:
                prefix_checks(records[-4:])
            pending.rename(out/f'{i:02d}.settled')
            print('verified',i+1,'of',stop,flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('--stop',type=int,choices=(4,16,80),default=4)
    ap.add_argument('--pilot',help='SHA-256 over all preceding records')
    ap.add_argument('--model',required=True,help='trusted argv as JSON')
    ap.add_argument('--physics',required=True,help='trusted argv as JSON')
    args = ap.parse_args()
    run(args.out,json.loads(args.model),json.loads(args.physics),args.stop,args.pilot)
