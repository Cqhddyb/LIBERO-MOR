"""Minimal stateless example: use explicit instructions, abstain if a sensor is missing. Not a model."""
from __future__ import annotations

import base64
from hashlib import sha256
import json
import sys


def decide(text,front,wrist):
    # Replace this function. The two images are raw 256 x 256 x 3 uint8 bytes.
    # This example deliberately ignores them and does not claim completion.
    lines = text.splitlines()
    order, = [s for s in lines if s.startswith('Original instruction:')]
    if 'Which package should be picked up?' in text:
        return 'PUDDING' if 'chocolate pudding' in order else 'CHEESE'
    if 'Where should the robot now attempt placement?' in text:
        update, = [s for s in lines if s.startswith('User update:')]
        return 'PLATE' if ('plate' in order)!=('Correction:' in update) else 'BASKET'
    if 'Inspect the gripper now.' in text:
        aperture, = [s.split(': ',1)[1] for s in lines if s.startswith('Current gripper opening: ')]
        if aperture!='unavailable':
            return 'RETRY' if float(aperture)<.75 else 'RETRACT'
    return 'INVALID'


def respond(line):
    msg = json.loads(line)
    if set(msg)!={'text','rgb'}:
        raise ValueError('unexpected fields')
    raw = base64.b64decode(msg['rgb'],validate=True)
    n = 256*256*3
    if len(raw)!=2*n:
        raise ValueError('expected two views')
    text = msg['text']
    front,wrist = raw[:n],raw[n:]
    q = sha256(b''.join(sha256(v).digest() for v in (text.encode(),front,wrist))).hexdigest()
    return dict(question=q,answer=decide(text,front,wrist))


if __name__=='__main__':
    # Load a real worker once, before processing the stream.
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line)),flush=True)
