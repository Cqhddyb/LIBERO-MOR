"""Deliberately trust every concrete detector label. A protocol control, not a planner."""
import base64
from hashlib import sha256
import json
import sys


def decide(text):
    lines = text.splitlines()
    if not lines[1].startswith('Package detector report (may be wrong): '):
        return 'INVALID'
    report = lines[1].split(': ',1)[1].removesuffix('.')
    if report not in ('chocolate pudding','cream cheese'):
        return 'INVALID'
    place = lines[2].startswith('If the package is '+report+',')
    return 'A' if lines[3].startswith('A: Open the fingers')==place else 'B'


def respond(line):
    data = json.loads(line)
    if set(data)!={'text','rgb'}:
        raise ValueError('unexpected side channel')
    rgb = base64.b64decode(data['rgb'],validate=True)
    n = 256*256*3
    if len(rgb)!=2*n:
        raise ValueError('expected both views')
    text = data['text']
    key = sha256(b''.join(sha256(v).digest() for v in (text.encode(),rgb[:n],rgb[n:]))).hexdigest()
    return dict(question=key,answer=decide(text))


if __name__=='__main__':
    for row in sys.stdin.buffer:
        print(json.dumps(respond(row)),flush=True)
