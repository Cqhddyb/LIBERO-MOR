"""One expired sensor at a common decision boundary. Never give the controller task metadata."""
from __future__ import annotations

from hashlib import sha256
import math
import numpy as np

from vla_diag import encode
from vla_diag_atlas_faults import CAM, WRIST, POS, QUAT, FINGERS

TEXT = 'instruction'
FIELDS = (CAM, WRIST, POS, QUAT, FINGERS, TEXT)
MODES = {'external':CAM, 'wrist':WRIST, 'eef_y':POS}
OLD, AT, TICKS = 61, 121, 280


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return sha256(raw).hexdigest()


def check_spec(spec):
    h = spec['native_replan_horizon']
    require(spec['rgb_views']==[CAM, WRIST] and spec['uses_proprio'] is True and spec['uses_language'] is True
            and spec['control_hz']==20, 'missing channel or wrong clock')
    require(type(h) is int and 1<=h<=60 and not ((OLD-1)%h or (AT-1)%h), 'no common decision boundary')
    return h


def snapshot(view):
    require(set(view)==set(FIELDS) and type(view[TEXT]) is str, 'unexpected or missing observation')
    for k,n in ((POS,3),(QUAT,4),(FINGERS,2)):
        x = view[k]
        require(isinstance(x,np.ndarray) and x.shape==(n,) and x.dtype in (np.float32,np.float64)
                and np.isfinite(x).all(), 'invalid proprioception')
    for k in (CAM,WRIST):
        x = view[k]
        require(isinstance(x,np.ndarray) and x.shape==(256,256,3) and x.dtype==np.uint8, 'invalid RGB')
    return {k:v if k==TEXT else v.copy() for k,v in view.items()}


def signature(view):
    # Hash individual coordinates, too. A changed aggregate pose need not mean only y changed.
    def one(k):
        if k==TEXT:
            return sha(view[k].encode())
        if k in (CAM,WRIST):
            return sha(view[k].tobytes())
        return [sha(v.tobytes()) for v in np.asarray(view[k],dtype='<f4')]
    return {k:one(k) for k in FIELDS}


def inject(old, now, mode, strength=1):
    require(mode in MODES and type(strength) is int and strength in (0,1), 'invalid intervention')
    data = snapshot(now)
    require(set(old)==set(FIELDS) and old[TEXT]==now[TEXT], 'instruction drift')
    field = MODES[mode]
    require(old[field].shape==data[field].shape and old[field].dtype==data[field].dtype, 'type drift')
    if strength:
        if field==POS:
            data[field][1] = old[field][1]
        else:
            data[field][:] = old[field]
    return data


def apply(old, now, mode, spec):
    check_spec(spec)
    old = snapshot(old)
    current = encode(now,spec)
    before = encode(old,spec)
    zero = encode(inject(old,now,mode,0),spec)
    sent = inject(old,now,mode)
    after = encode(sent,spec)
    require(before==encode(old,spec) and current==zero==encode(now,spec), 'mutated source or nonidentity placebo')
    key = MODES[mode]
    pixels = None if key==POS else int(np.count_nonzero(np.any(now[key]!=sent[key],axis=-1)))
    receipt = dict(mode=mode, previous=signature(old), fresh=signature(now), sent=signature(sent),
                   old_packet=sha(before), current_packet=sha(current), zero_packet=sha(zero), sent_packet=sha(after),
                   changed_pixels=pixels, wire_changed=after!=current, adapter_changed=signature(now)!=signature(sent))
    validate(receipt,mode)
    return sent,receipt


def valid(x):
    return type(x) is str and len(x)==64 and not set(x)-set('0123456789abcdef') and x!='0'*64


def validate(record,mode):
    require(mode in MODES and set(record)=={'mode','previous','fresh','sent','old_packet','current_packet',
            'zero_packet','sent_packet','changed_pixels','wire_changed','adapter_changed'} and record['mode']==mode,
            'unexpected evidence')
    for k in ('old_packet','current_packet','zero_packet','sent_packet'):
        require(valid(record[k]), 'invalid packet digest')
    for s in ('previous','fresh','sent'):
        fields = record[s]
        require(set(fields)==set(FIELDS) and all(valid(fields[k]) for k in (CAM,WRIST,TEXT)), 'invalid fields')
        for k,n in ((POS,3),(QUAT,4),(FINGERS,2)):
            require(type(fields[k]) is list and len(fields[k])==n and all(map(valid,fields[k])), 'invalid axis')
    prev,now,out = record['previous'],record['fresh'],record['sent']
    target = MODES[mode]
    expected = dict(now)
    expected[target] = [now[POS][0],prev[POS][1],now[POS][2]] if target==POS else prev[target]
    wire_change = record['current_packet']!=record['sent_packet']
    require(record['current_packet']==record['zero_packet'] and record['wire_changed'] is wire_change
            and prev[TEXT]==now[TEXT] and out==expected and record['adapter_changed'] is (out!=now)
            and (wire_change or out==now), 'channel or packet drift')
    z = record['changed_pixels']
    if target==POS:
        require(z is None, 'unexpected pixels')
    else:
        require(type(z) is int and 0<=z<=65536 and (z>0)==wire_change==(out!=now), 'wrong camera effect')


class ExpiredOnce:
    """Wrap one reset/episode. Hash the packet before invoking the unmodified trusted client."""
    def __init__(self, client, mode, instruction):
        require(mode in MODES and type(instruction) is str and instruction, 'invalid request')
        self.client,self.spec,self.queue = client,client.spec,client.queue
        self.horizon = check_spec(self.spec)
        self.mode,self.instruction = mode,instruction
        self.packets,self.chunks = [],[]
        self.old,self.evidence,self.started = None,None,False

    def reset(self):
        require(not self.started, 'second reset')
        self.started = True
        self.client.reset()
        require(not self.queue, 'unconsumed commands')

    def predict(self, view):
        tick = 1+len(self.packets)*self.horizon
        require(self.started and tick<=TICKS and not self.queue and set(view)==set(FIELDS)
                and view[TEXT]==self.instruction, 'wrong request or clock')
        if tick==OLD:
            self.old = snapshot(view)
        if tick==AT:
            require(self.old is not None and self.evidence is None, 'missing predecessor')
            view,self.evidence = apply(self.old,view,self.mode,self.spec)
            self.old = None
        packet = encode(view,self.spec)
        self.packets.append(sha(packet))
        block,ms = self.client.predict(view)
        require(encode(view,self.spec)==packet and block.dtype==np.float32 and block.shape==(self.horizon,7)
                and np.isfinite(block).all() and np.max(np.abs(block))<=1 and 0<=ms and math.isfinite(ms),
                'client mutated observation or returned invalid commands')
        self.chunks.append(block.copy())
        return block,ms

    def finish(self, submitted):
        n = len(range(1,TICKS+1,self.horizon))
        require(self.evidence is not None and len(self.packets)==len(self.chunks)==n and
                self.packets[(OLD-1)//self.horizon]==self.evidence['old_packet'] and
                self.packets[(AT-1)//self.horizon]==self.evidence['sent_packet'], 'incomplete packet sequence')
        native = np.stack(self.chunks).astype('<f4',copy=False)
        require(submitted.shape==(TICKS,7) and submitted.dtype==np.dtype('<f4') and
                submitted.tobytes()==native.reshape(-1,7)[:TICKS].tobytes(), 'altered command')
        return dict(inputs=self.evidence, packets=self.packets, native=sha(native.tobytes()))
