"""Private one-shot host. Receives only visible text lines; no access to test outcomes required."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import infer251 as worker
from infer251 import encode, require, sha

HERE = Path(__file__).resolve().parent


def pin(obj):
    return sha(encode(obj))


def response(q, record):
    keys = {'question','local_ns','token_digest','input_tokens','logits','letter','tie'}
    require(set(record) == keys and record['question'] == q and
            type(record['input_tokens']) is int and 0 < record['input_tokens'] <= 512 and
            type(record['local_ns']) is int and record['local_ns'] > 0 and
            type(record['token_digest']) is str and len(record['token_digest']) == 64 and
            all(ch in '0123456789abcdef' for ch in record['token_digest']) and len(record['logits']) == 2)
    answer = worker.result(*record['logits'])
    require(encode({k:record[k] for k in answer}) == encode(answer))


def gate(report):
    require(set(report) == {'profile','checks','ids'} and encode(report['profile']) == encode(worker.profile()))
    ids = report['ids']
    require(type(ids) is list and len(ids) == len(set(ids)) == 2 and all(type(i) is int and i >= 0 for i in ids))
    q = pin(dict(text=worker.SYNTHETIC))
    a,b = report['checks']
    for check in (a,b):
        response(q,check)
    require(dict(a,local_ns=0) == dict(b,local_ns=0))
    return pin(dict(ids=ids, profile=report['profile'], probe=dict(a,local_ns=0)))


def verify(doc, order, gate_pin):
    require(set(doc) == {'gate','order','calls'} and doc['order'] == pin(order) and gate(doc['gate']) == gate_pin
            and len(order) == len(set(order)) == len(doc['calls']))
    for key, row in zip(order,doc['calls'],strict=True):
        require(set(row) == {'wait_ns','worker'} and type(row['wait_ns']) is int)
        response(key,row['worker'])
        require(row['wait_ns'] >= row['worker']['local_ns'])
    return pin(doc)


def receive(proc):
    raw = proc.stdout.readline(10000)
    parsed = json.loads(raw)
    require(encode(parsed)+b'\n' == raw)
    return parsed


def persist(stream, obj):
    stream.write(encode(obj)+b'\n')
    stream.flush()
    os.fsync(stream.fileno())


def run(weights, root, expected, request=None, gate_pin=None):
    packets = []
    if request is not None:
        raw = request.read_bytes()
        packets = raw.splitlines()
        require(raw == b''.join(p+b'\n' for p in packets) and len(packets) > 0 and gate_pin is not None)
        require(all(worker.unpack(p) != worker.SYNTHETIC for p in packets))
    order = [sha(p) for p in packets]
    require(pin(order) == expected and len(order) == len(set(order)) and os.environ.get('CUDA_VISIBLE_DEVICES') == '')
    root.mkdir()
    cmd = [sys.executable,'-B','-u',str(HERE/'infer251.py'),str(weights)]
    with (root/'issued.jsonl').open('xb') as issued, (root/'returned.jsonl').open('xb') as returned:
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            g = receive(proc)
            actual = gate(g)
            require((gate_pin is None and not order) or gate_pin == actual)
            with (root/'synthetic.json').open('xb') as out:
                persist(out, g)
            calls = []
            for i, (q, packet) in enumerate(zip(order, packets, strict=True)):
                persist(issued, q)  # an uncertain answer is never a permission to issue again
                t = time.perf_counter_ns()
                proc.stdin.write(packet+b'\n')
                proc.stdin.flush()
                record = receive(proc)
                row = dict(wait_ns=time.perf_counter_ns()-t, worker=record)
                persist(returned,row)
                response(q, record)
                require(row['wait_ns'] >= record['local_ns'])
                calls.append(row)
                if i < 2 or (i+1) % 25 == 0:
                    print('verified',i+1,'of',len(order),flush=True)
            proc.stdin.close()
            require(not proc.stdout.read(1) and proc.wait(timeout=90) == 0)
    doc = dict(gate=g,order=expected,calls=calls)
    stamp = verify(doc,order,actual)
    with (root/'sealed.json').open('xb') as out:
        persist(out,doc)
    print('sealed',len(order),stamp,actual,flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('weights',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--order',required=True)
    ap.add_argument('--questions',type=Path)
    ap.add_argument('--gate')
    args = ap.parse_args()
    run(args.weights,args.out,args.order,args.questions,args.gate)
