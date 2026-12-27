"""A single lost sensor update at a registered replan. No simulator access in this wrapper."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-103-atlas-tbd-actuation-world'))
import closed_loop as core
from physical import (TICKS, base, commands, encode, need, read, references, save,
                      sha, store, verify_stream)
from vla_diag import contract, encode as packet
from vla_diag_atlas_faults import CAM, WRIST, POS, QUAT, FINGERS
from vla_diag_atlas_session import channels

PROTOCOL = 'codex-105-atlas-tbd-missed-observation-v1'
OLD, AT, STEP = 37, 49, 12
MODES = {'external':CAM, 'wrist':WRIST, 'eef_y':POS}
TEXT = 'instruction'
FIELDS = {CAM,WRIST,POS,QUAT,FINGERS,TEXT}
SPEC = contract(base.gate.adapter.INTERFACE)


def plan():
    src = core.locked()
    need(set(channels(SPEC))|{TEXT}==FIELDS and SPEC['uses_language'] and
         SPEC['native_replan_horizon']==STEP and OLD+STEP==AT, 'channel or horizon drift')
    jobs=[]
    for i,(t,r) in enumerate(references()):
        for mode in MODES:
            key=sha(encode([PROTOCOL,r['key'],mode,OLD,AT,1]))
            jobs.append(dict(slot=len(jobs), key=key, mode=mode, reference_index=i, reference_key=r['key'],
                             init=t.init, goal=t.goal, shard=i%2))
    need(len(set(r['key'] for r in jobs))==len(jobs)==60,'invalid roster')
    return dict(protocol=PROTOCOL, identity=src['identity'], controls=core.CONTROL_PIN,
                hz=20, steps=TICKS, previous=OLD, trigger=AT, horizon=STEP, jobs=jobs)


@lru_cache(maxsize=1)
def locked():
    v=plan()
    need(json.loads((HERE/'plan.json').read_bytes())==v, 'unregistered jobs')
    return v


def signatures(obs):
    # The adapter materialises state as float32 before model preprocessing.
    need(set(obs)==FIELDS and type(obs[TEXT]) is str, 'unexpected policy input')
    return {k:sha(x.encode() if k==TEXT else np.asarray(x,dtype=np.uint8 if k in (CAM,WRIST) else '<f4').tobytes())
            for k,x in obs.items()}


def hold(now,old,mode,*,strength=1):
    need(mode in MODES and type(strength) is int and strength in (0,1),'invalid channel')
    field=MODES[mode]
    need(set(old)==set(now)==FIELDS and old[TEXT]==now[TEXT] and
         old[field].shape==now[field].shape and old[field].dtype==now[field].dtype,'input mismatch')
    before=packet(now,SPEC)
    out={k:v.copy() if k!=TEXT else v for k,v in now.items()}
    if strength:
        if field==POS:
            out[field][1]=old[field][1]
        else:
            out[field][:]=old[field]
    need(packet(now,SPEC)==before and (strength or packet(out,SPEC)==before),'alias or placebo drift')
    return out


def evidence(now,old,sent,mode):
    need(packet(sent,SPEC)==packet(hold(now,old,mode),SPEC),'wrong sent observation')
    empty=hold(now,old,mode,strength=0)
    field=MODES[mode]
    photo=field in (CAM,WRIST)
    return dict(previous=signatures(old), current=signatures(now), delivered=signatures(sent),
                previous_packet=sha(packet(old,SPEC)), current_packet=sha(packet(now,SPEC)),
                zero_packet=sha(packet(empty,SPEC)), delivered_packet=sha(packet(sent,SPEC)),
                changed_pixels=int(np.count_nonzero(np.any(sent[field]!=now[field],axis=2))) if photo else None,
                position_xyz={k:np.asarray(v[POS],dtype='<f4').tolist()
                              for k,v in [('previous',old),('current',now),('delivered',sent)]})


class MissedUpdate:
    """Wrap the external process client, never its model. Epochs count model requests."""
    def __init__(self, client, mode):
        self.client, self.spec = client,client.spec
        self.mode, self.queue = mode,client.queue
        self.data = None
        self.calls = 0
        self.previous = None
        need(self.spec==SPEC and mode in MODES,'different receiver')

    def reset(self):
        need(self.calls==0,'one session per episode')
        self.client.reset()

    def predict(self, view):
        need(set(view)==FIELDS, 'unexpected observation keys')
        tick=1+self.calls*STEP
        self.calls+=1
        if tick==OLD:
            self.previous={k:v.copy() if k!=TEXT else v for k,v in view.items()}
        if tick==AT:
            need(self.data is None and self.previous is not None,'missing predecessor')
            sent=hold(view,self.previous,self.mode)
            self.data=evidence(view,self.previous,sent,self.mode)
            return self.client.predict(sent)
        return self.client.predict(view)


def delivered(data,job):
    field=MODES[job['mode']]
    need(data['current_packet']==data['zero_packet'],'zero control drift')
    for label in ('previous','current','delivered'):
        sig=data[label]
        need(set(sig)==FIELDS and all(re.fullmatch('[0-9a-f]{64}',s) for s in sig.values()) and
             re.fullmatch('[0-9a-f]{64}',data[label+'_packet']),'incomplete channel audit')
        xyz=np.asarray(data['position_xyz'][label],dtype='<f4')
        need(xyz.shape==(3,) and np.isfinite(xyz).all() and sig[POS]==sha(xyz.tobytes()),'position audit drift')
        need(sig[TEXT]==sha(references()[job['reference_index']][0].prompt.encode()),'prompt drift')
    now,old,sent=(data[k] for k in ('current','previous','delivered'))
    need(all(now[k]==sent[k] for k in FIELDS-{field}),'unregistered channel changed')
    changed=now[field]!=sent[field]
    pos=data['position_xyz']
    if field==POS:
        expected=pos['current'].copy()
        expected[1]=pos['previous'][1]
        need(pos['delivered']==expected and data['changed_pixels'] is None,'not Y-only')
    else:
        pixels=data['changed_pixels']
        need(sent[field]==old[field] and type(pixels) is int and 0<=pixels<=256**2 and
             changed==(pixels>0),'image did not match previous request')
    need(not changed or data['current_packet']!=data['delivered_packet'],'zero wire effect')
    return changed


def effect(row,ref):
    job=row['job']
    need(job['reference_key']==ref['key'],'mispaired reference')
    a,b=commands(ref['actions']),commands(row['actions'])
    why=[]
    if a[:AT-1].tobytes()!=b[:AT-1].tobytes():
        why.append('prior_commands_differ')
    if ref['detail']['states'][:AT-1]!=row['detail']['states'][:AT-1]:
        why.append('prior_states_differ')
    if not delivered(row['sensor'],job):
        why.append('no_input_difference')
    delta=np.abs(a[AT-1:AT-1+STEP].astype(float)-b[AT-1:AT-1+STEP])
    first=next((i+1 for i in range(AT-1,TICKS) if not np.array_equal(a[i],b[i])),None)
    xyz=row['sensor']['position_xyz']
    return dict(status='invalid' if why else 'eligible',reasons=why,
                changed_pixels=row['sensor']['changed_pixels'],
                y_mm=round(1000*abs(xyz['delivered'][1]-xyz['current'][1]),7) if job['mode']=='eef_y' else None,
                first_changed=first, first_chunk_changed=bool(delta.max()>0),max_abs_first_chunk=float(delta.max()))


def check(row,job,ref):
    need(row['plan']==sha(encode(locked())) and row['job']==job and row['replay']==core.replay_token(row),
         'receipt or replay mismatch')
    verify_stream(row['actions'],row['physical'],row['detail'])
    need(row['physical']['actuation'] is None and effect(row,ref)==row['effect'],'effect mismatch')
    changed=() if 'no_input_difference' in row['effect']['reasons'] else (AT,)
    return core.check_timing(row,changed=changed)


def matched(rows):
    need(rows and len(rows)%3==0, 'incomplete triples')
    for i in range(0,len(rows),3):
        group=rows[i:i+3]
        need({r['job']['mode'] for r in group}==set(MODES) and
             len({r['job']['reference_key'] for r in group})==1,'wrong paired inputs')
        for k in ('previous','current','previous_packet','current_packet'):
            need(all(r['sensor'][k]==group[0]['sensor'][k] for r in group),'unpaired '+k)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',plan())
    print('sensor plan',sha(encode(locked())),len(core.control_ledger()['rows']))
