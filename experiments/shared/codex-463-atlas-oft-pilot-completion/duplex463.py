"""Paired host and coordinator endpoints; use the frozen native frames and evidence checks."""
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import host463 as host
from duplex459 import (H, N, PLAN, ack, check_handshake, control, get, line, np, panel,
                       pin, read_line, relay, replay_key, require, send, sha, verify)


def first_signature(data):
    header, pixels = data.split(b'\n',1)
    state = panel.load(header)['state']
    del state['instruction']
    return pin([state,sha(pixels)])


def matched_request(request, starts, slot):
    """Called only on already-validated, durably claimed packets; never retry a refusal."""
    index = -1
    def send_once(data):
        nonlocal index
        if index==0:
            point = first_signature(data)
            if slot%2:
                require(starts.pop(slot-1,None)==point, 'directions saw different starting states')
            else:
                require(not starts, 'unfinished pair')
                starts[slot] = point
        index += 1
        return request(data)
    return send_once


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
    control(source,sink,'batch',PLAN,seal)
    return seal


def coordinate(kit, source, sink, hello, journal, guard, request):
    """Call exactly once per authorized batch. A refused ack or unknown delivery is terminal."""
    plan, batch = host.roster(kit)
    check_handshake(hello,plan['actor'])
    guard()
    send(sink,hello)
    summaries,rows,starts = [],[],{}
    for ticket, record, trial in batch:
        key = ticket['key']
        require(get(source,'physical',key) is None, 'bad attempt request')
        guard()
        finish = journal.claim(key,key,None,line(ticket))
        guard()
        send(sink,ack('physical',key,None))
        actual = get(source,'admitted',key)
        checked = matched_request(request,starts,ticket['slot'])
        stream = relay.Relay(plan,ticket['slot'],record,actual,hello,journal,guard,checked,lambda b:send(sink,b))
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
    final = get(source,'batch',PLAN)
    require(not starts and final==pin(rows), 'incomplete batch')
    guard()
    send(sink,ack('batch',PLAN,final))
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
