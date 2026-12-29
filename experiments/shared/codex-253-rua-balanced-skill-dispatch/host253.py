"""Single-use text-only host. No schedule, profile mapping or test label in the worker directory."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import sys
import time

import infer253 as worker
from infer253 import HERE, encode, require, sha
from host251 import persist, pin, receive, response


def gate(report):
    require(set(report)=={'ids','profile','checks'} and report['ids']==[32,33] and
            encode(report['profile'])==encode(worker.profile()))
    q = pin(dict(text=worker.SYNTHETIC))
    a,b = report['checks']
    for row in (a,b):
        response(q,row)
    require(dict(a,local_ns=0)==dict(b,local_ns=0))
    return pin(dict(ids=[32,33],profile=report['profile'],probe=dict(a,local_ns=0)))


def verify(doc,order,gate_pin):
    require(set(doc)=={'order','gate','calls'} and gate(doc['gate'])==gate_pin and doc['order']==pin(order)
            and len(set(order))==len(order)==len(doc['calls']))
    tokens = set()
    for key,row in zip(order,doc['calls'],strict=True):
        require(set(row)=={'worker','wait_ns'} and type(row['wait_ns']) is int)
        response(key,row['worker'])
        require(row['wait_ns']>=row['worker']['local_ns'])
        tokens.add(row['worker']['token_digest'])
    require(len(tokens)==len(order))
    return pin(doc)


def packets(request,expected,gate_pin):
    if request is None:
        require(gate_pin is None and expected==pin([]))
        return [],[]
    data = request.read_bytes()
    rows = data.splitlines()
    require(gate_pin is not None and rows and b''.join(line+b'\n' for line in rows)==data)
    require(all(worker.unpack(row)!=worker.SYNTHETIC for row in rows))
    order = [sha(k) for k in rows]
    require(len(order)==len(set(order)) and pin(order)==expected)
    return rows,order


def run(weights,root,expected,request=None,gate_pin=None):
    data,order = packets(request,expected,gate_pin)
    require(os.environ.get('CUDA_VISIBLE_DEVICES')=='')
    root.mkdir()
    cmd = [sys.executable,'-B','-u',str(HERE/'infer253.py'),str(weights)]
    calls = []
    with ExitStack() as stack:
        issued,returned = [stack.enter_context((root/(name+'.jsonl')).open('xb')) for name in ('issued','returned')]
        proc = stack.enter_context(subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE))
        report = receive(proc)
        actual = gate(report)
        require((not order and gate_pin is None) or actual==gate_pin)
        with (root/'synthetic.json').open('xb') as f:
            persist(f,report)
        for i,(key,text) in enumerate(zip(order,data,strict=True),1):
            persist(issued,key)
            start = time.perf_counter_ns()
            proc.stdin.write(text+b'\n')
            proc.stdin.flush()
            record = receive(proc)
            row = dict(worker=record,wait_ns=time.perf_counter_ns()-start)
            persist(returned,row)
            response(key,record)
            require(row['wait_ns']>=record['local_ns'])
            calls.append(row)
            if i<=2 or not i%25:
                print('verified',i,'of',len(data),flush=True)
        proc.stdin.close()
        require(not proc.stdout.read(1) and proc.wait(timeout=90)==0)
    doc = dict(order=expected,gate=report,calls=calls)
    receipt = verify(doc,order,actual)
    with (root/'sealed.json').open('xb') as f:
        persist(f,doc)
    print('sealed',len(order),receipt,actual,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('weights',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--order',required=True)
    ap.add_argument('--questions',type=Path)
    ap.add_argument('--gate')
    a = ap.parse_args()
    run(a.weights,a.out,a.order,a.questions,a.gate)
