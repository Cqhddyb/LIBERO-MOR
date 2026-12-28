"""Standard-library, one-in/one-out transport for trusted stateless RUA decision workers.

No simulator, model, archived panel, or verdict is loaded by this module.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import subprocess


def need(ok, why):
    if not ok:
        raise ValueError(why)


def encode(data):
    return json.dumps(data,allow_nan=False,sort_keys=True,separators=(',',':')).encode()


def strict_object(pairs):
    need(len(pairs)==len(dict(pairs)),'duplicate object key')
    return dict(pairs)


def payload(text,views):
    return encode(dict(text=text,rgb=base64.b64encode(views).decode('ascii')))+b'\n'


def parse_reply(line,k):
    need(line.endswith(b'\n') and len(line)<=4096,'worker must return one short JSON line')
    obj = json.loads(line,object_pairs_hook=strict_object)
    need(type(obj) is dict and set(obj)=={'question','answer'} and obj['question']==k and
         type(obj['answer']) is str and len(obj['answer'])<=64,'malformed or mismatched reply')
    return obj['answer']


@contextmanager
def worker(argv,timeout):
    """For trusted argv only. Timeout covers writing a request and reading its response."""
    need(argv and 0<timeout<=3600,'trusted worker command and positive timeout required')
    with ThreadPoolExecutor(max_workers=1) as io, subprocess.Popen(
            argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        def exchange(line):
            p.stdin.write(line)
            p.stdin.flush()
            return p.stdout.readline(4097)
        try:
            yield lambda line:io.submit(exchange,line).result(timeout=timeout)
            p.stdin.close()
            need(p.wait(timeout=timeout)==0 and not p.stdout.read(1),'unclean exit or unrequested reply')
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def save(path,obj):
    with path.open('xb') as f:
        f.write(encode(obj)+b'\n')
