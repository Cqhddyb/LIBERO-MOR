"""Synthetic-input gate for a single real policy. No physical tasks or trajectories."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_pi05_chunk as p

ADAPTER = '4611101f92a36592f40daad2c2e169a3dca3a08103314900faedb1e2e858cbfb'
ORDER = ('warm', 'direct', 'next', 'delegated', 'next_again', 'state_pos', 'state_neg', 'front', 'wrist', 'text')


def frame(case):
    p.need(case in ORDER,'case')
    y,x,c = np.indices((256,256,3),dtype=np.uint16)
    front = ((x + 3*y + 29*c) % 256).astype(np.uint8)
    wrist = ((5*x + 19*y + 7*c + 33) % 256).astype(np.uint8)
    if case in ('warm','front'):
        front.fill(0)
    if case in ('warm','wrist'):
        wrist.fill(0)
    text = 'Move the toy to the ' + ('basket.' if case=='text' else 'tray.')
    return {p.FRONT:front,p.WRIST:wrist,'instruction':text}


def commitment(a):
    return sha256(a.tobytes()).hexdigest()


def inspect(records):
    p.need([r['case'] for r in records] == list(ORDER),'missing call')
    rows = {r['case']:r for r in records}
    for r in records:
        p.need(set(r)=={'case','rgb','prompt','state','before','after','native','commands','clip','elapsed_ns'} and
               type(r['clip']) is int and 0<=r['clip']<=35 and type(r['elapsed_ns']) is int and r['elapsed_ns']>0,
               'call schema')
        obs = frame(r['case'])
        p.need(r['rgb']==[commitment(obs[k]) for k in (p.FRONT,p.WRIST)] and
               r['prompt']==sha256(obs['instruction'].encode()).hexdigest(),'input drift')
        p.need(r['state']=={'state_pos':1,'state_neg':-1}.get(r['case'],0),'state drift')
        for key in ('before','after'):
            p.need(type(r[key]) is list and len(r[key])==2 and all(type(i) is int and 0<=i<2**32 for i in r[key]),'key')
        for key in ('native','commands'):
            p.need(type(r[key]) is str and len(r[key])==64 and set(r[key])<=set('0123456789abcdef'),'hash')
        p.need(r['before'] != r['after'],'unchanged key')
    base = rows['direct']
    for case,r in rows.items():
        subsequent = case in ('next','next_again')
        p.need(r['before']==(base['after'] if subsequent else [0,p.SEED]) and
               r['after']==(rows['next']['after'] if subsequent else base['after']),'seed sequence')
    for case in ('delegated','state_pos','state_neg','next_again'):
        ref = rows['next'] if case=='next_again' else base
        p.need(all(rows[case][k]==ref[k] for k in ('native','commands','clip')),'reset, route or NC mismatch')
    sensitivity = {k:{f:rows[k][f]!=base[f] for f in ('native','commands')} for k in ('front','wrist','text')}
    return dict(calls=len(records),paired_blocks=2,placeholder_contrasts=2,changed=sensitivity,
                all_active=all(x['commands'] for x in sensitivity.values()),score=None,physical_ticks=0,
                anchor=p.digest([{k:v for k,v in r.items() if k!='elapsed_ns'} for r in records]))


def run():
    p.need(p.sha(Path(p.__file__))==ADAPTER and os.environ.get('XLA_PYTHON_CLIENT_PREALLOCATE')=='false',
           'adapter/environment')
    policy = p.Policy()
    import jax
    records = []
    key = lambda: np.asarray(jax.random.key_data(policy.model._rng)).tolist()
    for case in ORDER:
        if case not in ('next','next_again'):
            policy.reset()
        obs = frame(case)
        value = {'state_pos':1,'state_neg':-1}.get(case,0)
        saved = policy.model.infer
        observed = []

        def capture(packet):
            p.need(packet['observation/state'].tobytes()==bytes(32),'state not a placeholder')
            if value:
                packet['observation/state'] = value*np.linspace(.125,1,8,dtype=np.float32)
            result = saved(packet)
            observed.append(p.native(result))
            return result
        before = key()
        with patch.object(policy.model,'infer',capture):
            start = time.perf_counter_ns()
            actions = policy.predict(obs)
            elapsed = time.perf_counter_ns()-start
        raw, = observed
        expected = np.maximum(-1.,np.minimum(1.,raw[:5]))
        p.need(actions.dtype==np.float32 and actions.tobytes()==expected.tobytes(),'altered output')
        wire = np.asarray(json.loads(json.dumps(actions.tolist(),allow_nan=False)),dtype=np.float32)
        p.need(wire.tobytes()==actions.tobytes(),'wire precision')
        records.append(dict(case=case,rgb=[commitment(obs[k]) for k in (p.FRONT,p.WRIST)],
            prompt=sha256(obs['instruction'].encode()).hexdigest(),state=value,before=before,after=key(),
            native=commitment(raw),commands=commitment(wire),clip=int((abs(raw[:5])>1).sum()),elapsed_ns=elapsed))
    p.need(not {'mujoco','libero','robosuite'}.intersection(sys.modules),'unexpected simulator module')
    return dict(kind='real-model-synthetic-input',adapter=ADAPTER,records=records,checks=inspect(records))


if __name__ == '__main__':
    if sys.argv[1:]==['--read']:
        data = json.loads((HERE/'gate.json').read_bytes())
        p.need(data['adapter']==ADAPTER and data['kind']=='real-model-synthetic-input' and
               inspect(data['records'])==data['checks'],'invalid receipt')
        print(p.digest(data),data['checks'])
    else:
        p.need(sys.argv[1:]==['--measure'],'specify --read or --measure')
        print(json.dumps(run(),sort_keys=True,allow_nan=False))
