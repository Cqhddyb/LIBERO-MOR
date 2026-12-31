"""Custodian-only: one stateless request per key. No external command execution in this driver."""
import argparse
import gzip
from pathlib import Path
import sys
from threading import Timer
from time import perf_counter_ns as now

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read383 as audit
from read383 import (ROOT, HERE, PHASES, cue, enc, key, need, old, panel, permit, pin, read, roster,
                     save, sha, wire)
import run379 as transport


def setup(base,phase):
    order = permit(phase)
    need(base.is_dir() and not base.resolve().is_relative_to(ROOT) and
         read(HERE/'release.json')==order,'invalid grant or private base')
    return base/('MOR-383-'+phase+'-'+order['plan'][:12]),order


def sources(base,phase):
    ref = old.ref
    parent = ref.lock()
    root = base/('MOR-378-'+phase+'-'+parent[:12])
    entries = roster(phase)
    cache = {}
    for x in entries:
        k = x['source']
        if k not in cache:
            folder = root/str(x['case'][1])/k
            need(folder.resolve().is_relative_to(root.resolve()) and
                 read(folder/'issued.spent')==read(folder/'replay.spent')==k,'no matching original exposure')
            cache[k] = tuple((folder/f'f{j}.rgb').read_bytes() for j in (0,1))
        frames = cache[k]
        need(all(len(b)==wire.SIZE for b in frames) and list(map(sha,frames))==x['images'] and
             sha(wire.header(cue(x['case']),x['images']))==x['header'],'source drift')
    need(len(cache)*4==len(entries),'unexpected frame sharing')
    return cache


def check_raw(root,x,frames,record):
    k = key(x)
    folder = root/k
    need({p.name for p in folder.iterdir()}=={'issued.spent','tool.spent','tool.json','receipt.json'} and
         read(folder/'issued.spent')==k and read(folder/'tool.spent')==old.call_key(k,'tool') and
         read(folder/'receipt.json')==record and record['key']==k and
         list(map(sha,frames))==x['images'],'wrong private evidence')
    t = record['turn']
    reply = read(folder/'tool.json')
    need(enc(old.projection(reply,cue(x['case']),frames,'tool',t['wait_ns']))==enc(t),'raw response drift')


def ask(root,worker,x,frames):
    k = key(x)
    folder = root/k
    folder.mkdir()
    save(folder/'issued.spent',k)
    timer = Timer(old.LIMIT/1e9,transport.stop,(worker,))
    timer.start()
    try:
        turn = transport.ask(folder,worker,'tool',cue(x['case']),frames,now())
    finally:
        timer.cancel()
    record = dict(key=k,turn=turn)
    save(folder/'receipt.json',record)
    check_raw(root,x,frames,record)
    return record


def dispatch(base,phase,launch,admit):
    root,grant = setup(base,phase)
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',grant)
    cache = sources(base,phase)
    records,entries = [],roster(phase)
    with transport.endpoint(launch) as worker:
        for x,k in zip(entries,grant['keys'],strict=True):
            admit()
            need(not (root/'STOP').exists() and grant==read(HERE/'release.json') and key(x)==k,
                 'halt or permission drift')
            records.append(ask(root,worker,x,cache[x['source']]))
            print('verified',len(records),flush=True)
    need(grant==permit(phase) and not (root/'STOP').exists(),'final drift')
    doc = dict(plan=grant['plan'],phase=phase,records=records,
               summary=audit.summarize(records,entries,PHASES[phase]))
    save(root/'closed.json',doc)
    print('sealed',phase,pin(doc),len(records),flush=True)


def publish(base,phase):
    root,grant = setup(base,phase)
    need(read(root/'reserved.json')==grant and {p.name for p in root.iterdir()}==
         {'reserved.json','closed.json',*grant['keys']},'missing, extra or pending attempts')
    doc = read(root/'closed.json')
    cache = sources(base,phase)
    entries = roster(phase)
    for x,r in zip(entries,doc['records'],strict=True):
        check_raw(root,x,cache[x['source']],r)
    need(doc['phase']==phase and doc['plan']==grant['plan'] and enc(doc['summary'])==
         enc(audit.summarize(doc['records'],entries,PHASES[phase])),'aggregate drift')
    with (HERE/(phase+'.json.gz')).open('xb') as out:
        out.write(gzip.compress(enc(doc)+b'\n',mtime=0))
    print('published',pin(audit.verify(phase,grant['plan'])))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--publish',type=Path,required=True)
    cli.add_argument('phase',choices=PHASES)
    args = cli.parse_args()
    publish(args.publish.resolve(strict=True),args.phase)
