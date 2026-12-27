"""Run an Atlas trial via a local Policy process, a trusted physics peer and offline model peer."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from physical_peer import HERE, PIN, PLAN, PROTOCOL, encode, live, need, sha
sys.path.insert(0,str(HERE.parent/'codex-099-rua-atlas-release-feedback'))
from feedback import KEYS, ipc, validate_gate, validate_reply, wire
from run import model, write
import roborsi_live_host as host

STEPS = (140,100,40)


@contextmanager
def physics(command):
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        def exchange(request=None):
            if request is not None:
                process.stdin.write(encode(request)+b'\n')
                process.stdin.flush()
            raw = pool.submit(process.stdout.readline,526001).result(timeout=180)
            need(raw.endswith(b'\n') and len(raw)<=526000, 'no peer acknowledgement')
            return raw[:-1]
        try:
            need(json.loads(exchange()) == dict(protocol=PROTOCOL,keys=[c.key for c in PLAN],visual=live.JAW),
                 'physics handshake')
            yield exchange
            process.stdin.write(b'"end"\n')
            process.stdin.flush()
            need(process.wait(timeout=45)==0,'physics shutdown')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def session(index, exchange, infer):
    case = PLAN[index]
    packets, queries, bases = [], [], []

    def read(frame, keys):
        need(keys==KEYS and frame==len(queries)==len(bases) and frame<=3, 'invalid read')
        if not packets:
            packets.append(exchange(index))
        packet = packets[frame]
        stage, _, rgb = wire.unpack(packet)
        history = [q['reply']['choice'] for q in queries]
        meta = json.loads(packet)['meta']
        need(stage == frame and meta == case.meta(history,meta['opening']), 'history mismatch')
        obs = dict(zip(keys,[rgb[0],rgb[1],meta]))
        bases.append(host._reference('obs',{'frame':frame,'keys':list(keys),'values':host._snapshot_id(obs)}))
        return obs

    def gateway(method, options, images):
        need(method=='api.model.call' and len(bases)==len(queries)+1 and len(images)==2
             and set(options)=={'meta'}, 'unexpected request')
        views = []
        for data in images:
            with Image.open(BytesIO(data)) as img:
                need(img.mode=='RGB' and img.size==(256,256) and img.format=='PNG', 'camera mismatch')
                views.append(np.array(img))
        packet = wire.pack(options['meta'], np.stack(views))
        need(packet == packets[-1], 'worker did not forward actual authorized inputs')
        result = infer(packet)
        validate_reply(packet,result)
        queries.append(result)
        return dict(result=result['reply'],tokens=result['input_tokens']+result['reply']['tokens'])

    def execute(payload, steps):
        stage = len(packets)-1
        need(stage<3 and len(queries)==len(packets) and steps==STEPS[stage], 'wrong action schedule')
        reply = queries[stage]['reply']
        need(payload==dict(skill=reply['choice'],ref=bases[stage]), 'wrong request or observation')
        following = exchange(reply)
        need(wire.unpack(following)[0] == stage+1, 'no new physical observation')
        packets.append(following)
        return steps

    with TemporaryDirectory() as tmp:
        # The directory satisfies a local format check. No official module or service is loaded.
        root = ipc.external.synthetic_policy_root(Path(tmp)/'local')
        (root/'policy.py').write_bytes((HERE/'worker.py').read_bytes().replace(b'\r\n',b'\n'))
        receipt = ipc.run_external_policy(policy_root=root,policy_id='atlas-8b-local',phase='exam',seed=0,
            available_keys=KEYS,step_budget=280,observation_provider=read,action_executor=execute,
            model_provider=gateway,independent_check_passed=False,timeout_s=600,
            task=dict(suite='atlas-table',task_id=0,seed_index=0,init_state_id=case.init,sealed_holdout_touched=False))
    need(len(queries)==4 and receipt['transport']['worker_returncode']==0, 'unfinished dialogue')
    trace = receipt['trace']
    need(trace['declaration']==('done' if queries[3]['reply']['choice']=='DONE' else 'give_up'), 'declaration mismatch')
    # Finish only after the actual child declared. The worker never sees the replay or the score.
    row = json.loads(exchange(queries[3]['reply']))
    return dict(row=row, trace=trace, manifest=receipt['manifest'], queries=queries, bases=bases)


def validate(index, record):
    case = PLAN[index]
    row, trace = record['row'],record['trace']
    live.check_case(case,row,{},live.visual.load_receipt())
    ipc.external.validate_trace(trace,manifest=record['manifest'])
    need(trace['phase']=='exam' and trace['available_keys']==list(KEYS) and trace['seed']==0 and
         not trace['independent_check']['passed'] and not trace['autonomous_success'], 'IPC scored a result')
    need(record['manifest']['surface_manifest']['files']['policy.py']==sha((HERE/'worker.py').read_bytes().replace(b'\r\n',b'\n')),
         'different policy')
    events = trace['events']
    words = live.words(row)
    need([e['op'] for e in events]==['read','action','request.status']*3+['read',('done' if words[3]=='DONE' else 'give_up')]
         and events[-1]['declaration_source']==('adapter' if words[3]=='INVALID' else 'agent'), 'unverified declaration')
    usage = trace['model_usage']['by_source']
    need(not usage['policy'] and len(usage['gateway'])==len(record['queries'])==len(record['bases'])==4,
         'incorrect number of model calls')
    need(trace['timing']['simulation_steps']==280 and math.isclose(trace['timing']['inference_wait_ms'],
         sum(v['latency_ms'] for v in usage['gateway'])), 'clock drift')
    for k,(call,meter,decision) in enumerate(zip(record['queries'],usage['gateway'],row['online']['decisions'],strict=True)):
        meta = case.meta(words[:k],decision['opening'])
        need(decision['reply']==call['reply'] and call['prompt']==sha(wire.text(meta).encode()) and
             not decision['reused'] and events[3*k]['observation_ref']==record['bases'][k], 'decision mismatch')
        need(meter['method']=='api.model.call' and meter['response_sha256']==ipc.digest(call['reply']) and
             meter['tokens']==call['input_tokens']+call['reply']['tokens'] and call['input_tokens']>0 and
             decision['wait_ns']/1e6 >= meter['latency_ms'] >= call['reply']['ms'], 'usage mismatch')
        if k<3:
            act, status = events[3*k+1:3*k+3]
            need(act['charged_steps']==act['requested_steps']==act['executed_steps']==status['executed_steps']==STEPS[k]
                 and status['execution_state']=='executed' and act['budget_before']==280-live.TICKS[k]
                 and act['budget_after']==280-live.TICKS[k+1], 'budget or execution mismatch')
    return row


def run(out,model_command,physics_command,stop):
    out.mkdir(exist_ok=True,parents=True)
    need(not list(out.glob('*.pending')), 'unsettled attempt, investigate before continuing')
    completed = sorted(out.glob('*.json'))
    for i,prior in enumerate(completed):
        need(prior.name == f'{i:02d}.json','noncontiguous execution')
        saved = json.loads(prior.read_bytes())
        gate = json.loads((out/(saved['gate']+'.gate')).read_bytes())
        validate_gate(gate)
        need(sha(encode(gate)) == saved['gate'], 'wrong gate')
        validate(i,saved)
    if len(completed)>=stop:
        return
    with model(model_command) as (info, infer), physics(physics_command) as peer:
        gate = sha(encode(info))
        need(info['pin']==PIN,'wrong upper model')
        write(out/(gate+'.gate'),info)
        for i in range(len(completed),stop):
            lock = out/f'{i:02d}.pending'
            write(lock,dict(key=PLAN[i].key,gate=gate))
            record = dict(gate=gate, **session(i,peer,infer))
            validate(i,record)
            write(out/f'{i:02d}.json',record)
            lock.unlink()
            print('verified',i+1, 'of',stop,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('--stop',type=int,choices=[8,40],default=8)
    ap.add_argument('--model',required=True,help='trusted operator command as a JSON array')
    ap.add_argument('--physics',required=True,help='trusted operator command as a JSON array')
    a = ap.parse_args()
    run(a.out,json.loads(a.model),json.loads(a.physics),a.stop)
