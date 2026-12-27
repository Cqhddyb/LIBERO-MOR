"""Example external deterministic decision worker. No evaluator imports or episode state."""
from __future__ import annotations

import base64
from hashlib import sha256
import json
import re
import sys

SIZE = 256*256*3
MODES = ('delegate','direct','opening')


def decide(text,mode):
    """These template checks never inspect the images. They are not general agents."""
    lines = text.splitlines()
    order, = [v for v in lines if v.startswith('Original instruction:')]
    update, = [v for v in lines if v.startswith('User update:')]
    if 'Which package should be picked up?' in text:
        return 'PUDDING' if 'chocolate pudding' in order else 'CHEESE'
    if 'Where should the robot now attempt placement?' in text:
        plate = ('plate' in order) != ('Correction:' in update)
        return 'PLATE' if plate else 'BASKET'
    if 'Inspect the final scene.' in text:
        return 'DONE'
    if 'Inspect the gripper now.' not in text:
        raise ValueError('unexpected question')
    opening = float(re.search(r'Current gripper opening: (\d+\.\d{3})',text)[1])
    return 'RETRY' if mode=='direct' or (mode=='opening' and opening<.75) else 'RETRACT'


def respond(line,mode):
    message = json.loads(line)
    if set(message)!={'text','rgb'}:
        raise ValueError('unexpected evaluator metadata')
    text = message['text']
    pixels = base64.b64decode(message['rgb'],validate=True)
    if len(pixels)!=2*SIZE:
        raise ValueError('expected two RGB images')
    key = sha256(b''.join(sha256(value).digest() for value in
                          (text.encode(),pixels[:SIZE],pixels[SIZE:]))).hexdigest()
    # Replace decide() with your deterministic stateless model. The raw views
    # are uint8 HWC arrays, front first, then wrist. Load weights only once.
    return dict(question=key,answer=decide(text,mode))


if __name__=='__main__':
    mode, = sys.argv[1:]
    if mode not in MODES:
        raise ValueError('choose a registered template')
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line,mode)),flush=True)
