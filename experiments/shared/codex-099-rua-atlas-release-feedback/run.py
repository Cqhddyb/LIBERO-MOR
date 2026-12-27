"""Start one operator-supplied offline infer.py process. Resume only acknowledged receipts."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess

from feedback import encode, inputs, need, probe, sha, validate_gate, validate_reply

MANIFEST = '4e1f939ee3533d15034959f5cb665d432d0d916bfa7a9ba536e9290520cb78b3'


@contextmanager
def model(command):
    need(command, 'missing trusted launcher')
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        def receive(seconds):
            raw = pool.submit(process.stdout.readline, 16385).result(timeout=seconds)
            need(raw.endswith(b'\n') and len(raw) <= 16384, 'missing or oversized model response')
            obj = json.loads(raw)
            need(encode(obj)+b'\n' == raw, 'invalid model output')
            return obj

        def call(packet):
            need(len(packet)<526000 and b'\n' not in packet, 'invalid inference packet')
            process.stdin.write(packet + b'\n')
            process.stdin.flush()
            result = receive(120)
            validate_reply(packet, result)
            return result

        try:
            info = receive(300)
            validate_gate(info)
            yield info, call
            process.stdin.close()
            need(process.wait(timeout=40)==0, 'unclean exit')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def write(path, obj):
    with path.open('xb') as f:
        f.write(encode(obj)+b'\n')


def run(private, out, command):
    rows, packets = inputs(private)
    need(sha(encode(rows)) == MANIFEST and len(rows)==len(packets)==90, 'input roster drift')
    run_packets(packets, out, command)


def run_packets(packets, out, command, *, stage=2):
    """Shared read-only transport. The calling protocol must first validate its own input pin."""
    need(packets and all(isinstance(k,str) and len(k)==64 and not set(k)-set('0123456789abcdef')
                         for k in packets), 'bad query keys')
    out.mkdir(parents=True, exist_ok=True)
    need(not list(out.glob('*.pending')), 'unacknowledged inference; investigate before resuming')
    done = {p.stem for p in out.glob('*.json')}
    need(done <= packets.keys(), 'unrecognized receipts')
    for key in done:
        saved = json.loads((out/(key+'.json')).read_bytes())
        validate_reply(packets[key], {k:saved[k] for k in ('reply','input_tokens','prompt')})
    if len(done)==len(packets):
        print('complete; no model started')
        return
    with model(command) as (profile, call):
        session = sha(encode(profile))
        write(out/(session+'.gate'), profile)
        print('gate passed',session,flush=True)
        for i,(key, packet) in enumerate(packets.items()):
            if key in done:
                continue
            pending = out/(key+'.pending')
            write(pending,dict(session=session,key=key))
            receipt = probe(packet, call, expected_stage=stage)
            write(out/(key+'.json'),dict(gate=session, **receipt))
            pending.unlink()
            print('verified',i+1,len(packets),flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('packets',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('launcher',nargs=argparse.REMAINDER)
    args = ap.parse_args()
    run(args.packets, args.out, args.launcher)
