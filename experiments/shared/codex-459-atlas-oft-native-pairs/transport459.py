"""Trusted-side OFT packet gate for Atlas Native. No network, service, device or policy startup."""
from collections import deque
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import panel459 as panel
from panel459 import entry, H, KIT, N, pin, require, trial_key
from vla_diag import contract, encode, PROP, EXT, WRIST

PLAN = '12e5933f926ab06344c78a0660b07c20eff48c7ddb843e7f9d6625cb82210f22'
RESET = b'{"op":"reset"}\n'
ACK = b'{"reset": true}\n'
IMAGE = 256*256*3


def sha(blob):
    return sha256(blob).hexdigest()


def ownership(expected_pid, expected_uuid, actual_uuid, used_mib, pids):
    """Diagnose the same three post-load gates without disclosing other jobs or device IDs."""
    require(type(expected_pid) is int and expected_pid>0 and type(pids) is list and
            all(type(x) is int and x>0 for x in pids) and type(used_mib) is int and used_mib>=0 and
            all(type(x) is str and re.fullmatch(r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',x)
                for x in (expected_uuid,actual_uuid)), 'missing or invalid device evidence')
    facts = dict(compute_count=len(pids), includes_worker=expected_pid in pids,
                 only_worker=pids==[expected_pid], same_device=actual_uuid==expected_uuid,
                 model_memory=used_mib>1000)
    if not (facts['only_worker'] and facts['same_device'] and facts['model_memory']):
        raise ValueError('device gate refused: '+json.dumps(facts,sort_keys=True))
    return facts


def check_handshake(blob,actor):
    interface = dict(name='OpenVLA-OFT-joint-fixed-object',wrist=True,uses_language=True,uses_proprio=True,
                     horizon=H,revision=actor['policy'])
    expected = dict(interface=interface,file_sha256=actor['adapter'])
    require(blob==json.dumps(expected,allow_nan=False).encode()+b'\n', 'wrong native policy')
    return contract(interface)


def screen(packet):
    """Compare the raw native rows, *not* flipped RUA or preprocessed model images."""
    pixels = packet.split(b'\n',1)[1]
    require(len(pixels)==2*IMAGE,'incomplete native cameras')
    return {k:sha(pixels[i*IMAGE:(i+1)*IMAGE]) for i,k in enumerate(entry.gate.CAMERAS)}


def packet_id(actor, blob, instruction):
    # Derive the same typed-input identity as 455/456; JSON spacing or extra precision do not buy a retry.
    head, images = blob.split(b'\n',1)
    obj = panel.load(head)
    require(set(obj)=={'op','state','views'} and obj['op']=='predict' and obj['views']==[EXT,WRIST]
            and len(images)==2*IMAGE, 'unexpected worker fields')
    s = obj['state']
    require(type(s) is dict and set(s)=={'instruction',*PROP} and s['instruction']==instruction and
            tuple(PROP)==('robot0_eef_pos','robot0_eef_quat','robot0_gripper_qpos'), 'unexpected prompt or state')
    for k,n in PROP.items():
        require(type(s[k]) is list and len(s[k])==n and all(type(x) in (int,float) and math.isfinite(x)
                and abs(x)<=np.finfo(np.float32).max for x in s[k]), 'invalid state')
    require(.999<=math.hypot(*s['robot0_eef_quat'])<=1.001, 'invalid quaternion')
    text = instruction.encode('utf8')
    state = struct.pack('<9f',*(x for k in PROP for x in s[k]))
    typed = sha(struct.pack('<I',len(text))+text+images+state)
    return pin([actor,typed])


def decode(blob):
    require(type(blob) is bytes and 0<len(blob)<=65536, 'unexpected reply length')
    reply = panel.load(blob)
    require(type(reply) is dict and set(reply)=={'chunk','ms'} and
            json.dumps(reply,allow_nan=False).encode()+b'\n'==blob and type(reply['ms']) in (float,int)
            and 0<reply['ms']<120000, 'unframed or late response')
    chunk = reply['chunk']
    require(type(chunk) is list and len(chunk)==H and all(type(row) is list and len(row)==7 and
            all(type(x) in (float,int) and -1<=x<=1 for x in row) for row in chunk), 'bad motion')
    arr = np.asarray(chunk,dtype='<f4')
    require(arr.tolist()==chunk, 'lossy motion')
    return arr,reply['ms']


class Transport:
    """Plug into vla_diag_atlas_session.episode after physical reset; caller owns authority.

    ``exchange_once`` is supplied by the organizer. It must atomically spend the key and
    log the original input BEFORE sending it, then save the raw reply. A Python set only
    rejects duplicates locally; neither this object nor a roster is a permanent ledger.
    """
    def __init__(self, plan, slot, record, actual, handshake, claimed, exchange_once):
        require(pin(plan)==PLAN and type(slot) is int and 0<=slot<len(plan['jobs']), 'wrong panel or slot')
        self.actor, self.ticket = plan['actor'],plan['jobs'][slot]
        require(pin(record)==plan['records'][slot], 'unverified reference record')
        t = record['task']
        require(self.ticket==dict(key=trial_key(t,self.actor),slot=slot,request=t['request_id'],kit=KIT),
                'wrong ticket')
        # Independently bind the caller-provided reference to this roster, not just its request ID.
        # The verified kit and its fixed digest are mandatory at the host boundary.
        self.text = entry.gate.admit(record,actual)
        self.reference = dict(actual['rgb'])
        self.spec = check_handshake(handshake,self.actor)
        self.state, self.queue = 'new',deque()
        self.keys, self.packets, self.blocks = [],[],[]
        self.exchange_once = exchange_once
        require(type(claimed) is set and all(panel.digest(k) for k in claimed), 'invalid claim set')
        self.blocked = frozenset(plan['blocked_other_keys'])
        self.claimed = claimed

    def _send(self,key,blob):
        require(panel.digest(key) and key not in self.claimed and key not in self.blocked, 'spent or duplicate input')
        self.claimed.add(key)
        self.keys.append(key)
        return self.exchange_once(key,blob)

    def reset(self):
        previous, self.state = self.state, 'stopped'
        require(previous=='new' and not self.queue, 'duplicate reset or stale queue')
        require(self._send(pin(['reset',self.ticket['key']]),RESET)==ACK,'reset rejected')
        self.state = 'ready'

    def predict(self,obs):
        previous, self.state = self.state, 'stopped'
        require(previous=='ready' and not self.queue and len(self.blocks)<N//H,'invalid prediction boundary')
        require(set(obs)=={'instruction',EXT,WRIST,*PROP} and obs['instruction']==self.text,
                'unexpected instruction or privileged field')
        blob = encode(obs,self.spec)
        key = packet_id(self.actor,blob,self.text)
        if not self.packets:
            self.first = screen(blob)
            require(self.first==self.reference, 'first policy packet differs from the admitted views')
        self.packets.append(sha(blob))
        arr, ms = decode(self._send(key,blob))
        self.blocks.append(arr.tobytes())
        self.state = 'ready'
        return arr,ms

    def finish(self,actual):
        require(self.state=='ready', 'already sealed or interrupted')
        self.state = 'stopped'
        require(not self.queue and len(self.packets)==len(self.blocks)==N//H and len(self.keys)==N//H+1
                and type(actual) is np.ndarray and actual.shape==(N,7) and actual.dtype==np.dtype('<f4')
                and actual.tobytes()==b''.join(self.blocks), 'missing block or changed application')
        self.state = 'closed'
        return dict(wire_views=self.first,packets=list(self.packets),actions=sha(actual.tobytes()))
