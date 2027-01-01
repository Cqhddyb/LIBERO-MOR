"""Register expiring gripper authority at a fixed motor clock, distinct from blocking at handoff."""
from pathlib import Path
import os
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-472-rua-release-deadline'
sys.path.insert(0,str(OLD))
import reader472 as prev
import vla_diag_rua_expiring_authority as slot
from reader472 import d, need, digest, read, canonical, source
from deadline472 import sha, save, physical_key, v, host

VERSION = 'timed-gripper-authority-1'
REFERENCE = '9125c342b9867a56ee0857cfef3d724269eea7c066153e3396af916efedd0ebf'
CROSS = [(policy,mode) for policy in slot.POLICIES for mode in d.MODES]


def dependencies():
    return {**d.dependencies(),**{f.relative_to(d.ROOT).as_posix():source(f) for f in
            [Path(__file__).resolve(), Path(slot.__file__).resolve(), OLD/'reader472.py',
             OLD/'deadline472.py', OLD/'run472.py', d.ROOT/'scripts'/'vla_diag_rua_reply_margin.py']}}


def existing(cells):
    return {physical_key(digest(s['screen']['start']),u['trace']['commands']):(n,arm)
            for n,(_,s,_,units) in enumerate(cells) for arm,u in enumerate(units)}


def inputs(store,cells,rt):
    demo = {i:v.tapes(store,i,units) for i,units in v.originals().items()}
    for cell in cells:
        b = cell[0]
        pair = d.private_pair(store,cell,rt)
        motor = demo[b['start']][b['role']]
        need(all(v.override(motor,b['end'],bool(k))==src for k,src in enumerate(pair)),
             'unmatched demonstration or choice')
        yield (*pair,motor)


def arguments(src,row,policy,mode):
    return (*src,row['end'],40,policy,row['roundtrip_ns'],mode)


def build(store, *, check_history=True):
    import run472 as previous
    need(digest(prev.example())==REFERENCE, 'prior evidence drift')
    plan472, tapes472, cells = d.build(store,check_history=False)
    need(digest(previous.collect(store,plan472,tapes472,cells))==prev.SEAL, 'unverified controls')
    old = existing(cells)
    entries, tapes, records = [], {}, []
    for n,src in enumerate(inputs(store,cells,previous.rt)):
        row, scene, _, _ = cells[n]
        start = digest(scene['screen']['start'])
        for policy,mode in CROSS:
            args = arguments(src,row,policy,mode)
            schedule = slot.audit(*args)
            paths = slot.tapes(*args)
            need(slot.audit(*args,received=paths)==dict(schedule,preview=False), 'incorrect generator')
            keys = []
            for arm,y in enumerate(paths):
                commands = sha(y)
                key = physical_key(start,commands)
                keys.append(key)
                if key in old:
                    i,j = old[key]
                    need(i==n and y==src[j], 'old pair mismatch')
                elif key in tapes:
                    need(tapes[key]==y,'different alias')
                else:
                    need(key not in tapes472,'unregistered 472 alias')
                    entries.append(dict(cell=n,arm=int(arm==2),start=start,key=key,change=dict(commands=commands),
                                        blocks=digest([sha(y[i:i+280]) for i in range(0,7840,280)])))
                    tapes[key] = y
            records.append(dict(cell=n,schedule=schedule,keys=keys))
    if check_history:
        pending = {sha(y) for y in tapes.values()}
        for name in ('applied.bin','sent.bin'):
            for f in store.glob('*/'+name):
                need(f.resolve(strict=True)==f and f.is_file() and
                     (f.stat().st_size!=7840 or sha(f.read_bytes()) not in pending), 'unknown historical tape')
    plan = dict(version=VERSION,reference=REFERENCE,host=host.host_pin(),stack=plan472['stack'],
                sources=dependencies(),steps=280,hz=20,wall_ns=v.task.WALL_NS,
                entries=entries,records=records,unique_treatments=list(tapes))
    verify(plan,cells)
    return plan,tapes,cells


def verify(plan,cells):
    old = existing(cells)
    need(len(cells)==32 and len(old)==64 and plan['version']==VERSION and plan['reference']==REFERENCE and
         plan['host']==host.host_pin() and plan['sources']==dependencies() and
         (plan['steps'],plan['hz'],plan['wall_ns'])==(280,20,v.task.WALL_NS) and
         len(plan['records'])==128 and plan['stack']==read(OLD/'plan.json')['stack'], 'protocol changed')
    demo = v.originals()
    owned, used = {}, set()
    for q,rec in enumerate(plan['records']):
        n,j = divmod(q,len(CROSS))
        row,scene,_,units = cells[n]
        policy,mode = CROSS[j]
        h,ns = row['end'],row['roundtrip_ns']
        due = 1+(ns-1)//50_000_000//(4 if mode=='quarter' else 1)
        left = max(0,40-due)
        s = rec['schedule']
        motor = demo[row['start']][row['role']]['motion']['commands']
        source_ids = [u['trace']['commands'] for u in units]+[motor]
        status = 'active' if left else 'slot_expired' if h+due<280 else 'task_expired'
        need(rec['cell']==n and s==dict(preview=True,policy=policy,mode=mode,window=40,handoff=h,ticks=280,
             roundtrip_ns=ns,required=due,task_ticks_left=max(0,280-h-due),authority_ticks_left=left,
             first_authorized_tick=h+due+1 if left else None,status=status,sources=source_ids,
             changed_vs_no_reply=s['changed_vs_no_reply'],delivered=s['delivered']), 'timing mismatch')
        start = digest(scene['screen']['start'])
        keys = [physical_key(start,k) for k in s['delivered']]
        changes = s['changed_vs_no_reply']
        need(keys==rec['keys'] and len(keys)==3 and len(changes)==2 and
             all(type(x) is int and 0<=x<=left and (x>0)==(keys[k+1]!=keys[0]) for k,x in enumerate(changes)) and
             (keys[1]!=keys[2])==bool(left) and sum(changes)>=left, 'inconsistent alias or effect')
        if mode=='full':
            need(keys[0]==plan['records'][q-1]['keys'][0], 'fallback depended on latency')
        for arm,key in enumerate(keys):
            if key in old:
                need(old[key][0]==n,'wrong archived cell')
                used.add(key)
            elif key in owned:
                need(owned[key]==n,'wrong reused cell')
            else:
                entry = plan['entries'][len(owned)]
                need(entry==dict(cell=n,arm=int(arm==2),start=start,key=key,change=dict(commands=s['delivered'][arm]),
                                 blocks=entry['blocks']) and v.valid(entry['blocks']), 'wrong assignment')
                owned[key] = n
    need(list(owned)==plan['unique_treatments'] and len(owned)==len(plan['entries'])==64 and len(used)==32,
         'non-unique, incomplete or unknown intervention')
