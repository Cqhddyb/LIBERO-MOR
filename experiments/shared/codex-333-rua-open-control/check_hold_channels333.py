"""Public check of changed packets, with optional custodian-only channel verification."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-339-rua-visual-handover')]
import packet_channels333 as channels
import run_hold339 as hold
from run_hold339 import read, pin, encode, require, audit

SEAL = 'fdeebcb195da518d74f63ec5dbb5762240ff54b72878297eac38f93eb17e0ca6'


def measure(root):
    doc = audit.load(audit.HERE/'hold.json.gz')
    require(encode(audit.verify(doc,SEAL))==encode(read(audit.HERE/'hold-card.json')), 'changed public archive')
    jobs = audit.tickets()
    require(read(root/'reserved.json')==hold.contract() and len(jobs)==len(doc['trials'])==32, 'different panel')
    counts = {n:Counter() for n in (1,2)}
    for job,record in zip(jobs,doc['trials'],strict=True):
        unit = root/job['id']
        require(read(unit/'issued.json')==job and encode(hold.collect(root,job))==encode(record), 'different trial')
        private = read(unit/'online/sensor_private.json')
        task = audit.clean.schedule()[job['id'][:2]]
        text = audit.clean.atlas.SCENES[hold.TEST].detail(task['goal'])['instruction']
        require(pin(text)==job['registration']['instruction'], 'instruction mismatch')
        wire,proof = record['trial']['wire'],record['sensor']
        n = job['count']
        for phase in ('online','replay'):
            positions = read(unit/phase/'positions.json')
            require(encode(hold.reconstruct(private,positions,wire,text,n))==encode(proof), 'source mismatch')
        stats = counts[n]
        stats['trials']+=1
        for i,(obs,call) in enumerate(zip(private,wire['rows'],strict=True)):
            now = np.asarray(obs['state'],dtype='<f4')
            sent = now.copy()
            source = obs['source']//10
            if i!=source:
                stats['scheduled']+=1
                sent[1]=private[source]['state'][1]
            base = dict(instruction=sha256(text.encode('utf8')).hexdigest(),front=obs['front'],wrist=obs['wrist'])
            before,after = [dict(base,state=sha256(v.tobytes()).hexdigest()) for v in (now,sent)]
            diff = channels.changed(proof['live'][i],call['packet'],before,after)
            require(diff==([] if now.tobytes()==sent.tobytes() else ['state']), 'unexplained change')
            stats['packets']+=1
            stats['unchanged']+=int(not diff)
            stats.update(diff)
    return dict(source=SEAL,by_dose={str(n):{k:v[k] for k in ('trials','packets','scheduled','unchanged',
                *channels.FIELDS)} for n,v in counts.items()},new_camera_reads=0,new_actor_calls=0,score=None)


def public():
    """Public whole-packet differences cannot localize a channel."""
    doc = audit.load(audit.HERE/'hold.json.gz')
    require(encode(audit.verify(doc,SEAL))==encode(read(audit.HERE/'hold-card.json')), 'changed public archive')
    counts = {n:Counter() for n in (1,2)}
    for job,record in zip(audit.tickets(),doc['trials'],strict=True):
        stats = counts[job['count']]
        stats['trials']+=1
        sensor = record['sensor']
        for live,source,row in zip(sensor['live'],sensor['source_ticks'],record['trial']['wire']['rows'],strict=True):
            stats['packets']+=1
            stats['scheduled']+=int(source!=row['tick'])
            stats['unchanged']+=int(live==row['packet'])
            stats['unlocalized']+=int(channels.changed(live,row['packet']) is None)
    return dict(source=SEAL,by_dose={str(n):dict(v) for n,v in counts.items()},score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--public',action='store_true')
    mode.add_argument('--private',type=Path,help='retained first-party archive only')
    args = cli.parse_args()
    result = public() if args.public else measure(args.private)
    print(encode(result).decode())
