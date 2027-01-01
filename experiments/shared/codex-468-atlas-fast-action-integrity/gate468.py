"""Precommitted artificial controls for testing an isolated FAST worker.

CLI is read-only. A real forward requires separate authorization, external
reservations and an independently supervised worker. Never use task inputs.
"""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import preflight468 as cpu
from preflight468 import p, check

VERSION = 'atlas-fast-synthetic-gate-1'
PREFLIGHT = '54f967308544c7f29f6f30b979aef3b723649be13e9539e43aff106f08962883'
EPISODES = (('base','next'), ('base','next'), ('front',), ('wrist',), ('language',), ('position',))
STATE = dict(mean=[-.04651923477649689,.0344090573489666,.7645514011383057],
             std=[.10494329035282135,.1517655998468399,.37852993607521057])
pin = p.files.digest


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'


def frame(name):
    data = cpu.case('position' if name=='next' else name,dict(state=STATE))
    if name=='next':
        data['instruction'] = cpu.case('language',dict(state=STATE))['instruction']
    return data


def protocol():
    p.verify_code()
    cpu.c.fixed(Path(p.__file__),cpu.ADAPTER,True)
    cpu.c.fixed(Path(cpu.__file__),PREFLIGHT,True)
    check(p.SEED==60500 and p.INTERFACE['revision']==p.CHECKPOINT and p.INTERFACE['horizon']==10, 'wrong adapter')
    identity = [VERSION,p.CHECKPOINT,cpu.ADAPTER,p.SEED]
    service = pin(['service',*identity])
    requests, resets = [], []
    for ep,names in enumerate(EPISODES):
        resets.append(pin(['reset',service,ep]))
        for index,name in enumerate(names):
            input_id = p.fingerprint(p.observation(frame(name)))
            ref = dict(episode=ep,index=index,input=input_id)
            requests.append(dict(name=name,ref=ref,key=pin(['predict',service,ref])))
    check(len({r['ref']['input'] for r in requests})==6 and len({service,*resets,*(r['key'] for r in requests)})==15,
          'unexpected alias')
    return dict(version=VERSION,service=service,resets=resets,requests=requests,adapter=cpu.ADAPTER,
                seed=p.SEED,checkpoint=p.CHECKPOINT,generator=PREFLIGHT,authorized=False,physical_trials=0)


def issued(plan):
    out = [plan['service']]
    for r in plan['requests']:
        if r['ref']['index']==0:
            out.append(plan['resets'][r['ref']['episode']])
        out.append(r['key'])
    return out


def check_event(e):
    check(type(e) is dict and set(e)=={'normalized_zero','normalized_sha256','status','coefficients',
          'native_sha256','sent_sha256','ticks_clipped','channels_clipped','nonzero_ticks','nonzero_grip_ticks'},
          'action schema')
    for k in ('normalized_sha256','native_sha256','sent_sha256'):
        s = e[k]
        check(type(s) is str and len(s)==64 and set(s)<=set('0123456789abcdef'), 'digest')
    status,n = e['status'],e['coefficients']
    check(type(e['normalized_zero']) is bool and ((status=='decoded' and type(n) is int and n==70) or
          (status in ('missing_header','bpe_exception') and n is None) or
          (status=='coefficient_count' and type(n) is int and n>=0 and n!=70)), 'branch')
    if status!='decoded':
        check(e['normalized_zero'], 'unexpected fallback')
    channels = e['channels_clipped']
    ticks = e['ticks_clipped']
    check(type(channels) is list and len(channels)==7 and all(type(v) is int and 0<=v<=10 for v in
          [*channels,ticks,e['nonzero_ticks'],e['nonzero_grip_ticks']]) and
          max(channels)<=ticks<=sum(channels) and (ticks==0)==(e['native_sha256']==e['sent_sha256']) and
          channels[-1]<=e['nonzero_grip_ticks']<=e['nonzero_ticks'] and ticks<=e['nonzero_ticks'], 'counts')


def verify_block(native,sent,event):
    check_event(event)
    raw = p.integrity.block(native).astype(np.float32)
    expected = np.maximum(-1.,np.minimum(1.,raw))
    wire = np.array(json.loads(encode(sent.tolist())),np.float32)
    check(np.isfinite(raw).all() and sent.dtype==np.float32 and cpu.same(sent,expected) and cpu.same(wire,sent)
          and np.array_equal(np.signbit(raw[:,6]),np.signbit(sent[:,6])), 'wire or gripper')
    delta = raw!=sent
    check(event['native_sha256']==p.integrity.digest(raw) and event['sent_sha256']==p.integrity.digest(wire)
          and event['ticks_clipped']==int(delta.any(axis=1).sum()) and event['channels_clipped']==delta.sum(axis=0).tolist()
          and event['nonzero_ticks']==int((sent!=0).any(axis=1).sum())
          and event['nonzero_grip_ticks']==int(np.count_nonzero(sent[:,6])), 'decode / send mismatch')


def verify(plan,records):
    check(encode(plan)==encode(protocol()) and len(records)==8, 'incomplete gate')
    journal = [dict(interface=p.INTERFACE)]
    for original,r in zip(plan['requests'],records,strict=True):
        check(set(r)=={'ref','key','before','after','elapsed_ns','event','wire'} and
              encode(r['ref'])==encode(original['ref']) and r['key']==original['key'], 'request identity')
        check_event(r['event'])
        check(r['wire']==r['event']['sent_sha256'] and type(r['elapsed_ns']) is int and r['elapsed_ns']>0, 'receipt')
        for key in ('before','after'):
            check(type(r[key]) is list and len(r[key])==2 and all(type(v) is int and 0<=v<2**32 for v in r[key]), 'PRNG')
        index = r['ref']['index']
        check(r['before']==([0,p.SEED] if not index else records[0]['after']) and
              r['after']==records[index]['after'] and r['before']!=r['after'], 'seed sequence')
        if not index:
            journal.append(dict(reset=r['ref']['episode'],seed=p.SEED))
        journal += [dict(attempt=r['ref']),dict(receipt=r['ref'],event=r['event'])]
    same = [records[i]['event']==records[i+2]['event'] for i in range(2)]
    fields = ('normalized_sha256','native_sha256','sent_sha256')
    changed = {spec['name']:{k:rec['event'][k]!=records[0]['event'][k] for k in fields}
               for spec,rec in zip(plan['requests'][4:],records[4:],strict=True)}
    branches = dict(Counter(r['event']['status'] for r in records))
    ok = all(same) and all(d['sent_sha256'] for d in changed.values()) and branches=={'decoded':8}
    return dict(plan=pin(plan),calls=len(records),resets=6,same_blocks=same,changed=changed,branches=branches,
                interface_passed=ok,clipped_ticks=sum(r['event']['ticks_clipped'] for r in records),
                first_includes_compilation=True,score=None,authorized=False,physical_trials=0,
                journal_sha256=sha256(b''.join(map(encode,journal))).hexdigest(),
                anchor=pin([{k:v for k,v in r.items() if k!='elapsed_ns'} for r in records]))


def process(plan,policy,key_data,consume):
    """The caller must already have reserved this service; no retry path exists."""
    expected = encode(dict(interface=p.INTERFACE))
    def read_journal():
        path = policy.path
        check(path.resolve(strict=True)==path and os.path.samestat(path.stat(),policy.initial)
              and path.stat().st_size==policy.offset<50000, 'private log changed')
        return path.read_bytes()
    check(read_journal()==expected,'invalid initial journal')
    records = []
    for spec in plan['requests']:
        ref = spec['ref']
        if not ref['index']:
            consume(plan['resets'][ref['episode']])
            policy.reset()
            expected += encode(dict(reset=ref['episode'],seed=p.SEED))
            check(read_journal()==expected, 'reset mismatch')
        obs = frame(spec['name'])
        check(p.fingerprint(p.observation(obs))==ref['input'], 'generated packet drift')
        before = key_data()
        normal, observed = policy.actor.infer, []
        pending = expected + encode(dict(attempt=ref))

        def capture(data):
            check(not observed and read_journal()==pending and p.fingerprint(data)==ref['input'], 'unbound call')
            result = normal(data)
            observed.append(p.integrity.block(result['actions']).copy())
            return result

        consume(spec['key'])
        with patch.object(policy.actor,'infer',capture):
            start = perf_counter_ns()
            sent = policy.predict(obs)
            elapsed = perf_counter_ns()-start
        native, = observed
        raw = read_journal()
        event = json.loads(raw[len(pending):])['event']
        expected = pending + encode(dict(receipt=ref,event=event))
        check(raw==expected,'unexpected journal')
        verify_block(native,sent,event)
        records.append(dict(ref=ref,key=spec['key'],before=before,after=key_data(),elapsed_ns=elapsed,
                            event=event,wire=p.integrity.digest(sent)))
    checks = verify(plan,records)
    check(checks['journal_sha256']==sha256(read_journal()).hexdigest(), 'final journal')
    return dict(records=records,checks=checks)


def measure(plan,consume,attest):
    """Trusted organizer only. Not a grant. CLI cannot start this path."""
    check(__debug__ and sys.flags.isolated and sys.flags.dont_write_bytecode and
          os.environ.get('XLA_PYTHON_CLIENT_PREALLOCATE')=='false' and os.environ.get('JAX_PLATFORMS')=='cuda'
          and plan==protocol() and callable(consume) and callable(attest), 'invalid runtime')
    consume(plan['service'])
    actor = p.Policy()
    import jax
    check(not jax.config.x64_enabled and jax.default_backend()=='gpu', 'backend')
    attest()
    out = process(plan,actor,lambda:np.asarray(jax.random.key_data(actor.actor._rng)).tolist(),consume)
    attest()
    check(not {'mujoco','libero','robosuite'}.intersection(sys.modules), 'unexpected simulator')
    return out


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--read',type=Path,help='audit a completed receipt, never issue calls')
    args = parser.parse_args()
    plan = protocol()
    check(encode(plan)==encode(json.loads((HERE/'gate_plan.json').read_bytes())), 'plan changed')
    if args.read:
        r = json.loads(args.read.read_bytes())
        check(set(r)=={'records','checks'} and encode(r['checks'])==encode(verify(plan,r['records'])), 'changed report')
        print(pin(r),r['checks'])
    else:
        print(pin(plan),len(issued(plan)),'candidate identities only; not an authorization')
