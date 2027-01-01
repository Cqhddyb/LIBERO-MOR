"""Trusted native FAST client: charge every decoder branch and verify the independent worker log.

No worker, model or simulator is started here. The organizer must validate the
model gate, physical eligibility, execution receipts and permanent claims.
"""
from collections import Counter, deque
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import entry468 as roster
import transport459 as wire
import gate468 as gate
from gate468 import check, p
from transport459 import pin, sha, panel

ACTOR = dict(policy=roster.FAST,adapter=roster.ADAPTER,reset_seed=60500)
ENTRY = 'be630abc9d8e3c3cd87b5ba658233a8b5e16fb051a913b0b1369baca2be66e12'
N,H = 560,10


def inputs(blob,text):
    """Track both the raw float32 observation and the policy's transformed input.

    Do not append a host, episode index, arm or raw JSON bytes to make an old input new.
    """
    check(type(blob) is bytes and len(blob)<=2*wire.IMAGE+65536, 'bad packet')
    typed = wire.packet_id(ACTOR,blob,text)
    head,pixels = blob.split(b'\n',1)
    state = panel.load(head)['state']
    obs = {k:np.asarray(state[k],dtype=np.float32) for k in p.PROP}
    obs['instruction'] = text
    for i,k in enumerate((p.FRONT,p.WRIST)):
        obs[k] = np.frombuffer(pixels,np.uint8,count=wire.IMAGE,offset=i*wire.IMAGE).reshape(256,256,3)
    fingerprint = p.fingerprint(p.observation(obs))
    return (typed,pin(['fast-input',ACTOR,fingerprint])),fingerprint


def decode(raw):
    check(type(raw) is bytes and 0<len(raw)<=65536, 'bad reply')
    doc = panel.load(raw)
    check(type(doc) is dict and set(doc)=={'chunk','ms'} and json.dumps(doc,allow_nan=False).encode()+b'\n'==raw
          and type(doc['ms']) in (float,int) and 0<doc['ms']<120000, 'invalid response or duration')
    rows = doc['chunk']
    check(type(rows) is list and len(rows)==H and all(type(row) is list and len(row)==7 and
          all(type(x) in (float,int) and -1<=x<=1 for x in row) for row in rows), 'bad chunk')
    arr = np.asarray(rows,dtype='<f4')
    check(arr.tolist()==rows, 'non-float32 motion')
    return arr,doc['ms']


def check_log(data,episode,observations,blocks):
    """One reset + 56 attempt/receipt pairs. Feed a separately sealed exact journal slice."""
    check(type(data) is bytes and 0<len(data)<=200000 and type(episode) is int and episode>=0 and
          len(observations)==len(set(observations))==len(blocks)==N//H and all(panel.digest(k) for k in observations),
          'wrong audit length or input identity')
    lines = data.splitlines(keepends=True)
    check(len(lines)==1+2*(N//H) and lines[0]==gate.encode(dict(reset=episode,seed=p.SEED)), 'reset or length')
    counts = Counter()
    fallback_grip = clipped = 0
    channel_counts = np.zeros(7,dtype=int)
    for i,(frame,raw) in enumerate(zip(observations,blocks,strict=True)):
        ref = dict(episode=episode,index=i,input=frame)
        before,after = lines[1+2*i:3+2*i]
        check(before==gate.encode(dict(attempt=ref)) and type(raw) is bytes and len(raw)==H*7*4,'wrong attempt or bytes')
        msg = panel.load(after)
        check(type(msg) is dict and set(msg)=={'receipt','event'} and
              after==gate.encode(dict(receipt=ref,event=msg['event'])), 'missing or changed worker receipt')
        event = msg['event']
        gate.check_event(event)
        a = np.frombuffer(raw,dtype='<f4').reshape(H,7)
        bounds = np.abs(a)==1
        check(sha(raw)==event['sent_sha256'] and np.isfinite(a).all() and (np.abs(a)<=1).all() and
              np.count_nonzero(a[:,6])==event['nonzero_grip_ticks'] and
              np.count_nonzero((a!=0).any(axis=1))==event['nonzero_ticks'] and
              (bounds.sum(axis=0)>=event['channels_clipped']).all() and
              np.count_nonzero(bounds.any(axis=1))>=event['ticks_clipped'], 'incorrect applied action evidence')
        counts[event['status']] += 1
        if event['status']!='decoded':
            fallback_grip += event['nonzero_grip_ticks']
        clipped += event['ticks_clipped']
        channel_counts += event['channels_clipped']
    return dict(calls=len(observations),ticks=N,branches=dict(counts),fallback_ticks=N-H*counts['decoded'],
                nonzero_grip_on_fallback=fallback_grip,clipped_ticks=clipped,
                clipped_by_channel=channel_counts.tolist(),journal_slice=sha(data))


class Native:
    """Single attempt. exchange_once(keys,blob) MUST durably spend *all* keys before sending anything.

    Caller passes the complete set of historical and unknown claims. Local
    state is only an additional stop, not authorization or crash protection.
    """
    def __init__(self,slot,record,actual,handshake,episode,claimed,exchange_once):
        info = roster.verified(HERE/'entry.json',ENTRY)
        prior = roster.verified(roster.old.HERE/'plan.json',roster.OFT)
        check(info['identity']==ACTOR and info['ticks']==N and info['horizon']==H and
              type(slot) is int and 0<=slot<info['jobs'] and pin(record)==prior['records'][slot], 'roster drift')
        check(type(episode) is int and episode>=0 and callable(exchange_once) and type(claimed) is set and
              all(map(panel.digest,claimed)), 'missing guard or claim history')
        p.verify_code()
        check(roster.source(Path(p.__file__))==roster.ADAPTER and
              handshake==json.dumps(dict(interface=p.INTERFACE,file_sha256=roster.ADAPTER)).encode()+b'\n',
              'unrecognized worker handshake')
        self.spec = wire.contract(p.INTERFACE)
        self.trial = roster.trial_key(record['task'],ACTOR)
        self.text = roster.entry.gate.admit(record,actual)
        self.first = dict(actual['rgb'])
        self.episode = episode
        self.queue = deque()
        self.claimed = claimed
        self.observations,self.packets,self.blocks = [],[],[]
        self.exchange_once = exchange_once
        self.state = 'new'

    def _send(self,keys,blob):
        check(len(set(keys))==len(keys) and not self.claimed.intersection(keys),'reused or ambiguous input')
        self.claimed.update(keys)
        return self.exchange_once(keys,blob)

    def reset(self):
        previous,self.state = self.state,'stopped'
        check(previous=='new' and not self.queue, 'invalid reset')
        check(self._send((pin(['reset',self.trial]),),wire.RESET)==wire.ACK,'wrong reset reply')
        self.state = 'ready'

    def predict(self,obs):
        previous,self.state = self.state,'stopped'
        check(previous=='ready' and not self.queue and len(self.blocks)<N//H, 'wrong prediction boundary')
        check(type(obs) is dict and set(obs)=={'instruction',p.FRONT,p.WRIST,*p.PROP} and obs['instruction']==self.text,
              'unknown field or task')
        blob = wire.encode(obs,self.spec)
        keys,fingerprint = inputs(blob,self.text)
        if not self.packets:
            check(wire.screen(blob)==self.first,'first RGB not admitted')
        block,ms = decode(self._send(keys,blob))
        self.observations.append(fingerprint)
        self.packets.append(sha(blob))
        self.blocks.append(block.tobytes())
        self.state = 'ready'
        return block,ms

    def finish(self,applied,segment,expected):
        previous,self.state = self.state,'stopped'
        check(previous=='ready' and not self.queue and len(self.blocks)==len(self.packets)==N//H and
              type(applied) is np.ndarray and applied.shape==(N,7) and applied.dtype==np.dtype('<f4') and
              applied.tobytes()==b''.join(self.blocks), 'actuator drift or incomplete stream')
        check(type(segment) is bytes and sha(segment)==expected, 'independent log pin required')
        report = check_log(segment,self.episode,self.observations,self.blocks)
        self.state = 'closed'
        return dict(wire_views=self.first,packets=list(self.packets),actions=sha(applied.tobytes()),audit=report)
