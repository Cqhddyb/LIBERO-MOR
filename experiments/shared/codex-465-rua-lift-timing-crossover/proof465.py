"""Organizer-only cross-checks of the private append-only two-way journal. Never publish its contents."""
from contextlib import ExitStack, contextmanager
from pathlib import Path
import os
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from calibration465 import (H, encode, pin, sha, require, lift, match, services,
                            instrument, describe, score)
import pipes465 as pipes


@contextmanager
def connected(reg,worlds,labels,tapes,ledger,guard):
    with ExitStack() as stack:
        workers = {}
        pids = {os.getpid()}
        for k in match.ROLES:
            pid,workers[k] = stack.enter_context(pipes.connected(reg,k,worlds,labels,tapes,ledger,guard))
            require(pid not in pids and pid>0,'not isolated')
            pids.add(pid)
        yield workers


def claim(root,key,owner,offset):
    folder = root/key
    require(folder.resolve(strict=True)==folder,'wrong ledger')
    data = (folder/'request').read_bytes()
    require(lift.read(folder/'spent')==dict(owner=owner,offset=offset,request=sha(data)),'missing original spend')
    return data,(folder/'reply').read_bytes()


def compare(reg,label,tape,role,row,call,data,answer):
    """Rebuild the wire from private files, including challenge binding and the *unused* proposal."""
    k,tick = call['mode'],row['tick']
    text = label.encode()
    head = struct.pack('<II',tick,len(text))+text
    n = instrument.PIXELS//2
    raw = data[len(head):]
    channels = [sha(raw[:n]),sha(raw[n:2*n]),sha(raw[n*2:])]
    require(data.startswith(head) and len(raw)==2*n+36 and sha(text)==reg['text'] and
            sha(data)==call['input'] and pin([reg['text'],*channels])==call['packet'] and
            all(row['captures'][a]['channels']==channels for a in call['beneficiaries']), 'wire input drift')
    choice = k=='brain' and tick!=instrument.AT
    proposed = instrument.truncate(tape,instrument.intervention(role,k))[28*tick:28*(tick+H)]
    challenge = answer[:16]
    expect = (challenge+bytes.fromhex(sha(challenge+data))+bytes([0,int(choice)])+
              struct.pack('<Q',call['model_ns'])+proposed)
    require(len(challenge)==16 and sha(answer)==call['response'] and answer==expect and
            call['rows']==[sha(proposed[j:j+28]) for j in range(0,28*H,28)] and call['block']==sha(proposed),
            'wire proposal drift')
    return challenge


def audit_wire(root,role,reg,trace,label,tape):
    group = reg['group']
    data,reply = claim(root,group,group,None)
    require(data==encode(reg) and reply==encode(dict(measurement=pin(trace))),'wrong group receipt')
    for arm,key in reg['trials'].items():
        data,reply = claim(root,key,group,None)
        require(data==encode([reg['request'],arm]) and reply==encode(dict(measurement=pin(trace),
                commands=trace['commands'][arm])), 'wrong trial')
    for k,key in services(reg).items():
        data,reply = claim(root,key,key,None)
        out = lift.read(root/key/'reply')
        require(data==encode(dict(role=k,group=group,actor=reg[k])) and out['pid']>0 and out['exit']==0,
                'missing service close')
    spent = pipes.check_calls(reg,role,describe(tape),trace)
    challenges = set()
    for row in trace['rounds']:
        for call in row['calls']:
            data,answer = claim(root,call['key'],group,row['tick'])
            challenge = compare(reg,label,tape,role,row,call,data,answer)
            require(challenge not in challenges,'repeated challenge')
            challenges.add(challenge)
    require(len(spent)==len(challenges),'repeated input')
    return spent


def audit_trial(root,private,start,role,reg,arm,tape,unit):
    trial = score.job(start,role,reg,arm)
    key = trial['key']
    p = private/key
    data,reply = claim(root,pin(['world-reset',key]),key,None)
    require(data==encode(trial) and reply==encode(start['screen']['start']) and lift.read(p/'issued.spent')==key,
            'wrong reset')
    primary = unit['primary']
    actor = 'brain' if arm in ('brain','adaptive') else 'motor'
    expected = instrument.truncate(tape,instrument.intervention(role,actor))
    require((p/'applied.bin').read_bytes()==expected and primary['commands']==sha(expected) and
            primary['first']==lift.read(p/'first.json') and primary==lift.read(p/'measured.json') and
            sha((p/'input.bddl').read_bytes())==trial['bddl'], 'private actuator drift')
    for j,b in enumerate(primary['blocks']):
        rows = [expected[i:i+28] for i in range(28*j*H,28*(j+1)*H,28)]
        require(b['axes']==sha(b''.join(r[:24] for r in rows)) and b['grip']==sha(b''.join(r[24:] for r in rows))
                and b['applied']==sha(b''.join(rows)), 'split channel mismatch')
    token = score.replay_token(start,key,primary)
    replay_key = pin(['replay',key])
    data,reply = claim(root,replay_key,key,None)
    rec = lift.read(root/replay_key/'reply')
    require(data==encode(token) and token==lift.read(p/'replay.spent') and rec['pid']!=rec['primary_pid'] and
            rec['replay']==unit['replay'] and unit==lift.read(p/'verified.json'), 'private replay drift')
