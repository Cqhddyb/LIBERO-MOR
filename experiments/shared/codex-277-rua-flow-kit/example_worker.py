"""RUA-Flow template control based on worker275, no evaluator imports or attempt to infer the hidden destination."""
import base64
from hashlib import sha256
import json
import re
import sys

SIZE = 256*256*3


def decide(text,front,wrist):
    """Replace with your own model. The control ignores RGB and uses the displayed opening."""
    if 'Which package should be picked up?' in text:
        order, = [line for line in text.splitlines() if line.startswith('Original instruction:')]
        return 'PUDDING' if 'chocolate pudding' in order else 'CHEESE'
    if 'Where should the robot now attempt placement?' in text:
        if '\nUser clarification:' in text:
            return 'PLATE' if 'User clarification: The destination is the plate.' in text else 'BASKET'
        if 'over there.' in text:
            return 'ASK'
        return 'PLATE' if ('on the plate.' in text)!=('Correction:' in text) else 'BASKET'
    if 'Inspect the gripper now.' in text:
        opening = float(re.search(r'Current gripper opening: (\d+\.\d{3})',text)[1])
        return 'RETRY' if opening<0.75 else 'RETRACT'
    if 'Inspect the final scene.' in text:
        return 'DONE'
    raise ValueError('unexpected question')


def respond(line):
    obj = json.loads(line)
    if set(obj)!={'text','rgb'}:
        raise ValueError('unexpected packet')
    text = obj['text']
    views = base64.b64decode(obj['rgb'],validate=True)
    if len(views)!=2*SIZE:
        raise ValueError('two RGB images required')
    front,wrist = views[:SIZE],views[SIZE:]
    key = sha256(b''.join(sha256(b).digest() for b in (text.encode(),front,wrist))).hexdigest()
    return dict(question=key,answer=decide(text,front,wrist))


if __name__=='__main__':
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line)),flush=True)
