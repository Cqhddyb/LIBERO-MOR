#!/usr/bin/python3 -I
"""Deterministic abstention fixture, not a participant or a task solver. Standard library only."""
import base64
from hashlib import sha256
import json
import sys

SIZE = 256*256*3


def answer(text):
    _,user,query,field = text.split('\n')
    if field.startswith('Set the tool argument second_to_basket.'):
        return 'INVALID'
    if field.startswith('Set the tool argument selection.'):
        if query.startswith('Which container is this object in now?') and user.startswith('User: locate the '):
            return 'true'
        if query.startswith('Which container does the user request for the first named object?'):
            if ' in the basket and the ' in user:
                return 'INVALID'
            if ' in the wooden tray and the ' in user:
                return 'false'
    raise ValueError('not a composed/direct hand-back probe')


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'


def respond(line):
    msg = json.loads(line)
    if set(msg)!={'text','rgb'} or encode(msg)!=line:
        raise ValueError('bad packet')
    rgb = base64.b64decode(msg['rgb'],validate=True)
    if len(rgb)!=2*SIZE or rgb[:SIZE]==rgb[SIZE:]:
        raise ValueError('expected two different RGB8 frames')
    parts = msg['text'].encode(),rgb[:SIZE],rgb[SIZE:]
    key = sha256(b''.join(sha256(p).digest() for p in parts)).hexdigest()
    return encode(dict(answer=answer(msg['text']),question=key))


if __name__=='__main__':
    while line := sys.stdin.buffer.readline(530001):
        if len(line)>530000:
            raise ValueError('packet too long')
        sys.stdout.buffer.write(respond(line))
        sys.stdout.buffer.flush()
