"""First-pair control messages over two private, separately authenticated pipes.

No launcher or retry. The parent must gate both services (including the EGL UUID),
provide the unique persistent Journal with historical claims, and enforce timeouts
out of process. Only reset and predict packets ever go to the policy pipe.
"""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import host459 as host
from host459 import H, N, PLAN, check_handshake, np, panel, pin, relay, require, sha

MAX = 512*1024


def line(data):
    return json.dumps(data, sort_keys=True, separators=(',',':'), allow_nan=False).encode('ascii')+b'\n'


def send(stream, data):
    require(type(data) is bytes and 0<len(data)<=MAX and stream.write(data)==len(data), 'short send')
    stream.flush()


def read_line(stream, size):
    raw = stream.readline(size+1)
    require(0<len(raw)<=size and raw.endswith(b'\n'), 'bad line boundary')
    return raw


def get(stream, stage, key):
    raw = read_line(stream,MAX)
    obj = panel.load(raw)
    require(type(obj) is dict and set(obj)=={'stage','key','payload'} and obj['stage']==stage
            and obj['key']==key and raw==line(obj), 'unmatched control message')
    return obj['payload']


def ack(stage,key,payload):
    return line({'ack':pin([stage,key,payload])})


def control(source, sink, stage, key, payload):
    send(sink,line(dict(stage=stage,key=key,payload=payload)))
    require(read_line(source,128)==ack(stage,key,payload), 'stale or unacknowledged control')
    return True


def physical(kit, root, egl, source, sink, check):
    """Physical endpoint. The externally supplied device/stop check is never sent to the worker."""
    check()
    hello = read_line(source,4096)
    def grant(stage,ticket,proof):
        check()
        return control(source,sink,stage,ticket['key'],proof)
    def exchange(key,packet):
        # Native bytes only. The coordinator independently derives the typed key before sending.
        check()
        send(sink,packet)
        return read_line(source,65536)
    def accept(row):
        ticket = row['ticket']
        path = root/ticket['key']
        raw = host.read(path/'primary.json')
        check()
        return control(source,sink,'receipt',ticket['key'],dict(receipt=row,clock=raw['private']['clock'],
                       worker_ms=raw['online']['worker_ms'],process=host.read(path/'replay.json')))
    seal = host.serve(kit,root,egl,hello,grant,exchange,accept)
    check()
    control(source,sink,'pair',PLAN,seal)
    return seal


def replay_key(key):
    return pin(['replay',key])


def verify(payload, record, ticket, actual, proof, report):
    require(set(payload)=={'receipt','process','clock','worker_ms'}, 'unexpected evidence')
    row = payload['receipt']
    require(pin(row['actual'])==pin(actual) and pin(row['transport'])==pin(proof)
            and report['trial']==ticket['key'] and pin(report['transport'])==pin(proof), 'split ledgers disagree')
    panel.receipts.check(record,row,ticket,H)
    out,proc = row['result'],payload['process']
    expected = host.witness(ticket,proc['primary_pid'],proc['replay_pid'],out['physical'])
    require(pin(proc)==pin(expected) and out['replay']==expected['digest'], 'bad process record')
    first = out['physical']['process']['terminal']['strict_first']
    clock = payload['clock']
    times = host.clock_report(clock,N,first)
    ms = [r['worker_ms'] for r in report['exchanges'][1:]]
    require(len(ms)==N//H and pin(ms)==pin(payload['worker_ms']) and
            pin(np.percentile(ms,[50,95]).tolist())==pin(out['online']['worker_ms_p50_p95']) and
            times is not None and pin(times)==pin(out['online']['clock']), 'worker latency or host clock mismatch')
    wall = clock['wall_ns']
    require(clock['requests_ns']==clock['blocked_ns'] and len(clock['requests_ns'])==N//H and
            all(wall[i*H]<=a<b<=wall[i*H+1] for i,(a,b) in enumerate(clock['requests_ns'])),
            'worker wait assigned to wrong tick')
    return row


def coordinate(kit, source, sink, hello, journal, guard, request):
    """Call exactly once per authorized pair. A refused ack or unknown delivery is terminal."""
    plan, pair = host.roster(kit)
    check_handshake(hello,plan['actor'])
    guard()
    send(sink,hello)
    summaries,rows = [],[]
    for ticket, record, trial in pair:
        key = ticket['key']
        require(get(source,'physical',key) is None, 'bad attempt request')
        guard()
        finish = journal.claim(key,key,None,line(ticket))
        guard()
        send(sink,ack('physical',key,None))
        actual = get(source,'admitted',key)
        stream = relay.Relay(plan,ticket['slot'],record,actual,hello,journal,guard,request,lambda b:send(sink,b))
        guard()
        send(sink,ack('admitted',key,actual))
        for _ in range(1+N//H):
            stream.step(source)
        proof = get(source,'replay',key)
        report = stream.close(proof)
        guard()
        complete_replay = journal.claim(replay_key(key),key,None,line(proof))
        guard()
        send(sink,ack('replay',key,proof))
        raw = get(source,'receipt',key)
        complete_replay(line(raw))
        row = verify(raw,record,ticket,actual,proof,report)
        guard()
        finish(line(dict(receipt=pin(row),transport=report)))
        summaries.append(report)
        rows.append(row)
        guard()
        send(sink,ack('receipt',key,raw))
    final = get(source,'pair',PLAN)
    require(final==pin(rows), 'incomplete pair')
    guard()
    send(sink,ack('pair',PLAN,final))
    return dict(seal=final,receipts=rows,transport=summaries)


def launch(kit,root,gpu,uuid,stop):
    """Trusted launcher only, after both endpoint leases and one-shot service grants."""
    require(sys.platform=='linux' and sys.flags.dont_write_bytecode and sys.flags.no_site and
            os.environ.get('CUDA_VISIBLE_DEVICES')=='' and kit.is_absolute() and root.is_absolute(),
            'unqualified host')
    with os.fdopen(os.dup(1),'wb') as sink, os.fdopen(os.dup(0),'rb') as source:
        os.dup2(2,1)
        with open(os.devnull,'rb') as null:
            os.dup2(null.fileno(),0)
        with host.camera.exclusive_device(gpu) as egl:
            def check():
                require(os.environ['ATLAS_POLICY_DEVICE']==uuid and not os.path.lexists(stop)
                        and not os.path.lexists(root/'STOP'), 'device changed or manual stop')
                host.camera.visible(gpu,set())
            return physical(kit,root,egl,source,sink,check)
