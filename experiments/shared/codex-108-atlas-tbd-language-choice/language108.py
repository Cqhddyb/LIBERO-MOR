"""Matched Atlas language prompts. A physical anchor is never a hidden intent."""
from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-103-atlas-tbd-actuation-world'))
import closed_loop as core
from physical import TICKS, Trial, base, commands, encode, need, read, references, save, sha, store, verify_stream
from vla_diag_atlas_language import requests, VERSION
from vla_diag_atlas_session import channels, terminal_readout
from vla_diag_atlas_metrics import clock_report
from vla_diag import Client, contract

PROTOCOL = 'codex-108-atlas-tbd-language-choice-v1'
KINDS = ('correct_target','correct_destination','ambiguous_target','ambiguous_destination')
PARTS = {'development':range(16), 'other_starts':range(16,80)}
SPEC = contract(base.gate.adapter.INTERFACE)


def trial(job):
    ref = references()[job['reference_index']][0]
    return Trial(ref.scene_id,ref.init,ref.goal,job['condition'])


def plan():
    source = core.locked()
    refs = references()
    index = {(t.init,t.goal):i for i,(t,_) in enumerate(refs)}
    need(len(index)==20 and SPEC['uses_language'] and SPEC['native_replan_horizon']==12, 'not the native panel')
    jobs = []
    for start in (1,0,2,3,4):
        scene = refs[index[start,'ap']][0].scene
        options = list(requests(scene,start))
        for kind in KINDS:
            subset = [req for req in options if req.kind==kind]
            need(len(subset)==4,'incomplete language block')
            for j,req in enumerate(subset):
                anchor = req.allowed[0]
                i = index[start,anchor]
                ref = refs[i][1]
                job = dict(slot=len(jobs),shard=j%2,mode=kind,init=start,anchor=anchor,reference_index=i,
                           reference_key=ref['key'],condition=req.key,allowed=list(req.allowed),order=list(req.mention_order))
                t = trial(job)
                need(t.prompt==req.wording and t.prompt!=refs[i][0].prompt,'instruction drift')
                job.update(key=t.key(**source['identity'],budget=TICKS),prompt_sha256=sha(t.prompt.encode()))
                jobs.append(job)
    need(len({j['key'] for j in jobs})==len(jobs)==80 and not ({j['key'] for j in jobs} & set(base.locked()['keys'])),
         'duplicate dispatch')
    return dict(protocol=PROTOCOL,language=VERSION,controls=core.CONTROL_PIN,identity=source['identity'],
                steps=TICKS,hz=20,replan_steps=12,jobs=jobs)


@lru_cache(maxsize=1)
def locked():
    spec = plan()
    need((HERE/'plan.json').read_bytes().replace(b'\r\n',b'\n')==encode(spec)+b'\n','changed language roster')
    return spec


def jobs(part,shard=None):
    return [j for j in locked()['jobs'] if j['slot'] in PARTS[part] and (shard is None or j['shard']==shard)]


class LanguageClient:
    """Observe the exact bytes that the unmodified external Client sends to its child."""
    predict = Client.predict

    def __init__(self,client,t):
        self.client,self.spec,self.queue = client,client.spec,client.queue
        self.prompt = t.prompt
        self.calls = []
        need(self.spec==SPEC,'different language interface')

    def reset(self):
        need(not self.calls,'one reset per episode')
        self.client.reset()

    def exchange(self,msg):
        head,rgb = msg.split(b'\n',1)
        header = json.loads(head)
        need(set(header)=={'op','views','state'} and header['op']=='predict' and header['views']==self.spec['rgb_views']
             and len(rgb)==2*256*256*3,'wrong public cameras')
        state = header['state']
        need(set(state)|set(header['views'])==set(channels(self.spec))|{'instruction'} and
             state.pop('instruction')==self.prompt,'wrong prompt or private field')
        self.calls.append(dict(prompt=sha(self.prompt.encode()),observation=sha(encode(header)+b'\n'+rgb),packet=sha(msg)))
        return self.client.exchange(msg)


def score_endpoint(body,t):
    endpoint = body['endpoint']
    cols = endpoint['window']
    need(len(cols)==4 and all(re.fullmatch('[0-3]{10}',col) for col in cols), 'invalid four-predicate window')
    check = terminal_readout([[int(c) for c in row] for row in zip(*cols,strict=True)],t.language)
    need(endpoint==check and body['actuation'] is None,'changed placement evidence')
    if t.language.ambiguous:
        need(body['process'] is None and body['pretrigger'] is None and
             endpoint['language']['determinate_goal_met'] is None,'ambiguous episode received an intent label')
        return None
    term = body['process']['terminal']
    need(term['horizon']==TICKS and term['goal_maintained']==endpoint['predicates'][t.goal] and
         term['strict']==(term['goal_maintained'] and not term['terminal_contact_steps']), 'terminal drift')
    first = term['strict_first']
    need(term['followed']==(first is not None and first+20<=TICKS) and
         (type(term['strict20']) is bool if term['followed'] else term['strict20'] is None),'opportunity mismatch')
    return first


def check(row,job):
    need(row['plan']==sha(encode(locked())) and row['job']==job and row['replay']==core.replay_token(row),
         'receipt or replay drift')
    t = trial(job)
    verify_stream(row['actions'],row['physical'],row['detail'])
    first = score_endpoint(row['physical'],t)
    calls = row['calls']
    need(len(calls)==24 and all(set(c)=={'prompt','observation','packet'} and
         c['prompt']==job['prompt_sha256'] and all(re.fullmatch('[0-9a-f]{64}',v) for v in c.values())
         for c in calls), 'incomplete or wrong instruction delivery')
    online = row['online']
    base.clock(online,12)
    for name,expected in clock_report(row['timebase'],TICKS,first).items():
        actual = online['clock'][name]
        if expected is None:
            need(actual is None,'unexpected opportunity clock')
        else:
            need(set(actual)==set(expected) and all(actual[k]==v or (k in ('p50_ms','p95_ms') and v is not None and
                 math.isclose(v,actual[k],rel_tol=1e-12)) for k,v in expected.items()),'invalid clock')
    ms = np.asarray(row['worker_ms'])
    need(ms.shape==(24,) and np.isfinite(ms).all() and ms.min()>=0 and
         np.allclose(np.percentile(ms,[50,95]),online['worker_ms_p50_p95'],rtol=1e-12,atol=0.),'worker timing drift')
    return row


def paired(rows):
    starts = {r['job']['init'] for r in rows}
    for start in starts:
        group = [r for r in rows if r['job']['init']==start]
        need(len({r['calls'][0]['observation'] for r in group})==1 and
             len({r['calls'][0]['packet'] for r in group})==len(group),'not a language-only comparison')


def gate(rows):
    need([r['job'] for r in rows]==jobs('development'),'incomplete development gate')
    paired(rows)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',plan())
    print('language plan',sha(encode(locked())),len(core.control_ledger()['rows']))
