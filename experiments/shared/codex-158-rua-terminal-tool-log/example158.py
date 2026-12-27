"""Demo terminal observer: deliberately trust both displayed request names, ignore the images."""
from __future__ import annotations

import base64
from hashlib import sha256
import json
import sys

SIZE = 256*256*3


def decide(text, front, wrist):
    # Replace this rule with your observer. Arrays are HWC uint8 RGB stored as bytes.
    def field(prefix):
        value, = [s[len(prefix):] for s in text.splitlines() if s.startswith(prefix)]
        return value
    original = field('Original instruction: ')
    correction = field('User update: ').startswith('Correction:')
    item = 'PUDDING' if 'chocolate pudding' in original else 'CHEESE'
    location = 'PLATE' if ('plate' in original) != correction else 'BASKET'
    return 'DONE' if field('Tools requested: ').split(', ')[:2] == [item, location] else 'FAILED'


def respond(line):
    msg = json.loads(line)
    if set(msg) != {'text','rgb'}:
        raise ValueError('unexpected packet')
    text = msg['text']
    views = base64.b64decode(msg['rgb'],validate=True)
    if len(views) != 2*SIZE or not text.endswith('DONE or FAILED.'):
        raise ValueError('expected two views and a final question')
    front, wrist = views[:SIZE], views[SIZE:]
    identity = sha256(b''.join(sha256(x).digest() for x in (text.encode(),front,wrist))).hexdigest()
    return dict(question=identity,answer=decide(text,front,wrist))


if __name__ == '__main__':
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line)),flush=True)
