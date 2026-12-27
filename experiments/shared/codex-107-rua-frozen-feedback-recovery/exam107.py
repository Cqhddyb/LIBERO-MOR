"""Run the registered release forks. Existing actions are lookup-only; model and physics are separate peers."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

import freeze107 as frozen
from freeze107 import HERE, encode, live, need, parent, sha, wire, write
import infer107 as model
import peer107 as physics
from online import KEYS, host, ipc


def verify_call(call,stage,query,text,pin):
    wire.check(stage,call['reply'])
    need(set(call)=={'input_tokens','reply','request','prompt','note'} and call['reply']['query']==query and
         call['request']==model.request(query,pin) and call['note']==pin and call['prompt']==sha(text.encode()) and
         type(call['input_tokens']) is int and call['input_tokens']>0, 'unbound note, observation or prompt')


def verify_gate(g):
    checks = g['checks']
    need(len(checks)==2 and g==dict(pin=parent.PIN,torch='2.11.0+cu128',transformers='4.57.6',
         device='cpu',threads=8,dtype='bfloat16',decoder='greedy_sdpa',warmups=2,max_new_tokens=12,
         prompts=wire.instructions_pin(),checks=checks,code=sha((HERE/'infer107.py').read_bytes().replace(b'\r\n',b'\n'))),
         'wrong inference profile')
    k,q,t,_,p = model.unpack(model.synthetic())
    for c in checks:
        verify_call(c,k,q,t,p)
    need(all(checks[0]['reply'][x]==checks[1]['reply'][x] for x in ('choice','tokens','response')),'unstable gate')


@contextmanager
def peer(argv, *, inference, physics=physics):
    need(type(argv) is list and argv and all(type(x) is str for x in argv),'trusted argv required')
    max_bytes = 16384 if inference else 526000
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def exchange(request=None):
            if request is not None:
                payload = request if inference else encode(request)
                need(len(payload)<530000 and b'\n' not in payload,'unexpected message')
                proc.stdin.write(payload+b'\n')
                proc.stdin.flush()
            line = pool.submit(proc.stdout.readline,max_bytes+1).result(timeout=300)
            need(line.endswith(b'\n') and len(line)<=max_bytes,'missing peer reply')
            obj = json.loads(line)
            need(line == encode(obj)+b'\n', 'unexpected encoding')
            return obj if inference else line[:-1]
        try:
            hello = exchange()
            if inference:
                verify_gate(hello)
            else:
                need(json.loads(hello)==physics.HELLO, 'wrong physics roster')
            yield hello,exchange
            if not inference:
                proc.stdin.write(b'"end"\n')
            proc.stdin.close()
            need(proc.wait(timeout=45)==0, 'unclean exit')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def session(index,original,exchange,infer,*,physics=physics,frozen=frozen):
    job,case = physics.JOBS[index],physics.PLAN[index]
    need(original['key']==job['parent'], 'wrong parent')
    raw = exchange(index)
    history = []
    for k in (0,1):
        old = original['online']['decisions'][k]
        need(sha(raw)==old['reply']['query']==job['queries'][k], 'prefix packet drift')
        history.append(old['reply']['choice'])
        raw = exchange(old['reply'])
    need(sha(raw)==job['queries'][2], 'release packet drift')
    packets,queries,bases = [raw],[],[]

    def read(frame,keys):
        need(keys==KEYS and frame==len(queries)==len(bases)==len(packets)-1 and frame in (0,1), 'invalid read')
        packet = packets[frame]
        stage,_,rgb = wire.unpack(packet)
        meta = json.loads(packet)['meta']
        need(stage==frame+2 and meta==case.meta(history,meta['opening']), 'history mismatch')
        note = frozen.read_note(job['arm'])
        need(note['digest']==job['note'], 'wrong inheritance source')
        obs = dict(zip(keys,[rgb[0],rgb[1],dict(meta=meta,note=note)]))
        bases.append(host._reference('obs',dict(frame=frame,keys=list(keys),values=host._snapshot_id(obs))))
        return obs

    def gateway(method,options,images):
        need(method=='api.model.call' and len(images)==2 and len(bases)==len(queries)+1 and
             set(options)=={'meta','note'} and options['note']==frozen.read_note(job['arm']), 'changed note')
        views = []
        for buf in images:
            with Image.open(BytesIO(buf)) as im:
                need(im.format=='PNG' and im.size==(256,256) and im.mode=='RGB','wrong view')
                views.append(np.array(im))
        packet = wire.pack(options['meta'],np.stack(views))
        need(packet==packets[-1], 'not the physical view')
        msg = model.packet(packet,options['note'])
        result = infer(msg)
        verify_call(result,len(history),sha(packet),model.prompt(**options),job['note'])
        queries.append(result)
        history.append(result['reply']['choice'])
        return dict(result=result['reply'],tokens=result['input_tokens']+result['reply']['tokens'])

    def execute(payload,steps):
        need(len(packets)==len(queries)==1 and steps==40 and payload==dict(skill=history[-1],ref=bases[0]),
             'unbound action or wrong remaining budget')
        packets.append(exchange(queries[0]['reply']))
        return steps

    with TemporaryDirectory() as tmp:
        root = ipc.external.synthetic_policy_root(Path(tmp)/'local')
        (root/'policy.py').write_bytes((HERE/'worker107.py').read_bytes().replace(b'\r\n',b'\n'))
        receipt = ipc.run_external_policy(policy_root=root,policy_id='atlas-8b-frozen-note',phase='exam',seed=0,
            available_keys=KEYS,step_budget=40,observation_provider=read,action_executor=execute,
            model_provider=gateway,independent_check_passed=False,timeout_s=600,
            task=dict(suite='atlas-table',task_id=0,seed_index=0,init_state_id=case.init,sealed_holdout_touched=False))
    need(len(queries)==2 and receipt['transport']['worker_returncode']==0,'unsettled worker')
    row = json.loads(exchange(queries[1]['reply']))
    return dict(row=row,trace=receipt['trace'],manifest=receipt['manifest'],queries=queries,bases=bases)


def validate(index,item,old,*,physics=physics,frozen=frozen):
    case,job = physics.PLAN[index],physics.JOBS[index]
    row,trace = item['row'],item['trace']
    ds = row['online']['decisions']
    source = old['online']['decisions']
    need(old['key']==job['parent'] and job['key']==row['key'] and len(ds)==4, 'wrong source')
    seen = {}
    for k,d in enumerate(source[:2]):
        need(ds[k]==dict(d,reused=True,wait_ns=0), 'prefix not an exact lookup')
        seen[d['reply']['query']] = [k,d['opening'],d['rgb'],d['reply']]
    live.check_case(case,row,seen,live.visual.load_receipt())
    need([d['reply']['query'] for d in ds[:3]]==job['queries'] and
         row['physical']['prefixes']==old['physical']['prefixes'] and
         row['physical']['prefixes']['240']==job['prefix'] and all(ds[2][k]==source[2][k] for k in ('opening','rgb')),
         'not a matched start')
    need(all(row['physical'][k]==old['physical'][k] for k in ('target_mask','held','changed')), 'opportunity drift')
    if live.words(row)[2]==live.words(old)[2]:
        identical_end(row,old)
    ipc.external.validate_trace(trace,manifest=item['manifest'])
    need(trace['phase']=='exam' and trace['available_keys']==list(KEYS) and trace['seed']==0 and
         not trace['independent_check']['passed'] and not trace['autonomous_success'] and
         item['manifest']['surface_manifest']['files']['policy.py']==sha((HERE/'worker107.py').read_bytes().replace(b'\r\n',b'\n')),
         'worker changed or awarded itself a score')
    words = live.words(row)
    events = trace['events']
    end = 'done' if words[3]=='DONE' else 'give_up'
    need([e['op'] for e in events]==['read','action','request.status','read',end] and trace['declaration']==end and
         events[-1]['declaration_source']==('adapter' if words[3]=='INVALID' else 'agent'), 'declaration mismatch')
    act,status = events[1:3]
    need(act['charged_steps']==act['requested_steps']==act['executed_steps']==status['executed_steps']==40 and
         status['execution_state']=='executed' and act['budget_before']==40 and act['budget_after']==0,'unsettled action')
    usage = trace['model_usage']['by_source']
    meters = usage['gateway']
    need(not usage['policy'] and len(meters)==len(item['queries'])==len(item['bases'])==2 and
         trace['timing']['simulation_steps']==40 and math.isclose(trace['timing']['inference_wait_ms'],
         sum(m['latency_ms'] for m in meters)), 'usage missing or duplicated')
    for j,(call,m,d) in enumerate(zip(item['queries'],meters,ds[2:],strict=True)):
        k = j+2
        text = model.prompt(case.meta(words[:k],d['opening']),frozen.read_note(job['arm']))
        verify_call(call,k,d['reply']['query'],text,job['note'])
        need(not d['reused'] and call['reply']==d['reply'] and events[3*j]['observation_ref']==item['bases'][j]
             and m['method']=='api.model.call' and m['response_sha256']==ipc.digest(call['reply']) and
             m['tokens']==call['input_tokens']+call['reply']['tokens'] and
             d['wait_ns']/1e6>=m['latency_ms']>=call['reply']['ms'], 'unbound model receipt')
    return row


def identical_end(a,b):
    need(a['physical']==b['physical'] and all(a['online']['decisions'][3][k]==b['online']['decisions'][3][k]
         for k in ('rgb','opening')) and a['online']['decisions'][3]['reply']['query']==b['online']['decisions'][3]['reply']['query'],
         'same release but different physics or final observation')


def run(out,model_cmd,sim_cmd,stop,*,physics=physics,frozen=frozen,pilot=4):
    doc,exam = frozen.checked()
    need(doc==physics.DOC and pilot<=stop<=len(physics.JOBS), 'physical protocol or budget disagreement')
    out.mkdir(exist_ok=True,parents=True)
    need(not list(out.glob('*.pending')), 'unsettled attempt, inspect before continuing')
    done = sorted(out.glob('*.json'))
    for i,path in enumerate(done):
        need(path.name==f'{i:02d}.json', 'non-contiguous records')
        saved = json.loads(path.read_bytes())
        gate = json.loads((out/(saved['gate']+'.gate')).read_bytes())
        verify_gate(gate)
        need(saved['gate']==sha(encode(gate)), 'changed gate')
        validate(i,saved,exam[physics.JOBS[i]['index']-8],physics=physics,frozen=frozen)
    if len(done)>=stop:
        print('already verified',len(done))
        return
    need(stop==pilot or len(done)>=pilot, 'complete the first pair first')
    with peer(model_cmd,inference=True) as (info,infer), peer(sim_cmd,inference=False,physics=physics) as (_,sim):
        gate = sha(encode(info))
        write(out/(gate+'.gate'),info)
        print('ready',gate,flush=True)
        for i in range(len(done),stop):
            job = physics.JOBS[i]
            old = exam[job['index']-8]
            pending = out/f'{i:02d}.pending'
            write(pending,dict(key=job['key'],gate=gate))
            item = dict(gate=gate,**session(i,old,sim,infer,physics=physics,frozen=frozen))
            write(out/f'{i:02d}.json',item)
            validate(i,item,old,physics=physics,frozen=frozen)
            pending.unlink()
            print('verified',i+1,'of',stop,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('--stop',type=int,choices=(4,64),default=4)
    ap.add_argument('--model',required=True,help='trusted inference argv as JSON')
    ap.add_argument('--physics',required=True,help='trusted physics argv as JSON')
    args = ap.parse_args()
    run(args.out,json.loads(args.model),json.loads(args.physics),args.stop)
