"""Trusted demo for the terminal protocol. Always says FAILED, never inspects the images."""
from __future__ import annotations

import base64
from hashlib import sha256
import json
import sys

SIZE = 256*256*3


def decide(text,front,wrist):
    # Replace this with your own stateless model. Each camera is 256x256x3 uint8 HWC RGB.
    return 'FAILED'


def respond(line):
    msg = json.loads(line)
    if set(msg)!={'text','rgb'}:
        raise ValueError('unexpected packet')
    text = msg['text']
    views = base64.b64decode(msg['rgb'],validate=True)
    if len(views)!=2*SIZE or not text.startswith('Inspect the final scene.'):
        raise ValueError('expected two views and a terminal question')
    front,wrist = views[:SIZE],views[SIZE:]
    identity = sha256(b''.join(sha256(x).digest() for x in (text.encode(),front,wrist))).hexdigest()
    return dict(question=identity,answer=decide(text,front,wrist))


if __name__=='__main__':
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line)),flush=True)
