"""Recover action boundaries and raw physical geometry, never an official score, from 052."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'codex-052-robotwin-fastwam-independent-check'
TRACE='trace_lift_pot_seed0_expertcheck_20261226.json'
PIN='b711fc43dc7162f04b989285f32da453d3f3bfd65112eecbd929ecd3d865c567'
CANONICAL='cc90f7e9e5da5fc25548acaeec7e3ba0a8e4f8cbd77b8f77ce4913d1cfc6a06e'
THRESHOLDS={'strict':(.82,.03,.8),'relaxed':(.80,.05,.7),'weak':(.75,.10,.5)}
FIELDS=('pot_pose','left_tcp_xyz','right_tcp_xyz','left_contact_xyz','right_contact_xyz','scene_contact_count')


def need(condition,msg):
    if not condition:
        raise ValueError(msg)


def encode(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,ensure_ascii=False,separators=(',',':')).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source(path=SOURCE/TRACE):
    raw=path.read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==PIN,'expected canonical expert-check trace')
    obj=json.loads(raw)
    need(obj.pop('trace_sha256')==sha(encode(obj))==CANONICAL,'changed trace')
    meta=obj['metadata']
    need((meta['task_name'],meta['policy_name'],meta['task_config'],meta['seed_base'],meta['test_num'])==
         ('lift_pot','FastWAM','demo_clean',100000,1),'unexpected task or starting seed')
    return obj


def vector(a,n):
    need(type(a) is list and len(a)==n and all(type(x) in (float,int) and math.isfinite(x) for x in a),'invalid vector')
    return a


def geometry(s):
    z=vector(s['pot_pose']['p'],3)[2]
    w,x,y,v=vector(s['pot_pose']['q'],4)
    norm=w*w+x*x+y*y+v*v
    need(abs(norm-1)<1e-5,'invalid orientation')
    up=1-2*(x*x+y*y)/norm
    d=[math.dist(vector(s[k+'_tcp_xyz'],3), vector(s[k+'_contact_xyz'],3)) for k in ('left','right')]
    need(type(s['scene_contact_count']) is int and s['scene_contact_count']>=0,'missing contact ledger')
    values=dict(pot_height_m=z,pot_up_alignment=up,left_tcp_contact_distance_m=d[0],right_tcp_contact_distance_m=d[1])
    flags={key:z>height and max(d)<distance and up>cosine for key,(height,distance,cosine) in THRESHOLDS.items()}
    return values,flags


def recover(doc):
    events=doc['events']
    need(Counter(e['kind'] for e in events)==doc['event_counts']==dict(executed_action=131,observation=132,
         physical_state=8058,policy_rpc=119),'count drift')
    actions,frames=[],[]
    first={k:None for k in THRESHOLDS}
    start=0
    for index,e in enumerate(events):
        need(e['index']==index,'event ordering')
        if e['kind']=='physical_state':
            t=len(frames)+1
            need(t==e['physical_frame'] and e['phase']==('policy' if t<=8038 else 'terminal_hold'),'physical order')
            values,flags=geometry(e)
            need(all(abs(e[k]-v)<1e-12 for k,v in values.items()) and e['components']==flags,'metric drift')
            for k in flags:
                if flags[k] and first[k] is None:
                    first[k]=t
            frames.append({k:e[k] for k in FIELDS})
        elif e['kind']=='executed_action':
            command=vector(e['action'],14)
            need(e['ok'] is True and e['error'] is None and e['action_type']=='qpos' and
                 sha(encode(command))==e['action_sha256'],'bad action')
            hold=len(actions)>=111
            need(e['source']==('terminal_hold' if hold else 'policy') and len(frames)>start,'action boundary')
            if hold:
                need(command==actions[110]['command'] and len(frames)==start+1,'hold changed')
            actions.append(dict(command=command,source=e['source'],first=start+1,last=len(frames)))
            start=len(frames)
    need(start==len(frames)==8058 and len(actions)==131 and actions[110]['last']==8038,'uncovered states')
    return actions,frames,first


def audit():
    contract=json.loads((SOURCE/'contract.json').read_bytes())
    need({k:tuple(v[q] for q in ('pot_height_m_gt','tcp_contact_distance_m_lt','pot_up_alignment_gt'))
          for k,v in contract['thresholds'].items()}==THRESHOLDS and
          contract['terminal_hold']['required_physical_frames']==20,'thresholds')
    actions,frames,first=recover(source())
    counts=[a['last']-a['first']+1 for a in actions]
    hold=[geometry(f)[1] for f in frames[8038:]]
    return dict(protocol='codex-106-robotwin-fastwam-replay-v1',input_lf=PIN,canonical=CANONICAL,
                seed_base=100000,effective_seed_stored=False,initial_sim_state_stored=False,
                policy_actions=111,repeated_action_calls=20,physical_checks=len(frames),
                first_geometry_pass=first,hold_counts={k:sum(v[k] for v in hold) for k in THRESHOLDS},
                action_substeps=counts,actions_sha256=sha(encode(actions)),geometry_sha256=sha(encode(frames)),
                new_policy_calls=0,physics_replay=False,admitted_trials=0,official_flag_used=False)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    args=ap.parse_args()
    doc=audit()
    path=HERE/'archive.json'
    if args.write:
        with path.open('xb') as out:
            out.write(encode(doc)+b'\n')
    need(encode(doc)+b'\n'==path.read_bytes().replace(b'\r\n',b'\n'),'archive report drift')
    print({k:v for k,v in doc.items() if k!='action_substeps'})
