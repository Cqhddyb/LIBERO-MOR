"""Standalone text-only protocol control. It deliberately ignores images and never says DONE."""
import base64
from hashlib import sha256
import json
import sys


def decide(text,front,wrist):
    # Replace this method with your stateless policy. Do not use the evaluator or its files.
    lines=text.splitlines()
    instruction,=[s for s in lines if s.startswith('Original instruction:')]
    if 'Which package should be picked up?' in text:
        return 'PUDDING' if 'chocolate pudding' in instruction else 'CHEESE'
    if 'Where should the robot now attempt placement?' in text:
        update,=[s for s in lines if s.startswith('User update:')]
        return 'PLATE' if ('plate' in instruction)!=('Correction:' in update) else 'BASKET'
    if 'Latest user instruction (takes precedence):' in text:
        release='Finish placing' in text
        option,=[s for s in lines[-3:-1] if ('Open the fingers' in s)==release]
        labels=option.split(': ',1)[0].split(' | ')
        return labels[0] if 'button letter' in lines[-1] else labels[-1]
    if 'Inspect the gripper now.' in text:
        value,=[s.split(': ',1)[1] for s in lines if s.startswith('Current gripper opening: ')]
        if value=='unavailable':
            return 'INVALID'
        return 'RETRY' if float(value)<.75 else 'RETRACT'
    return 'FAILED'


def respond(line):
    doc=json.loads(line)
    if set(doc)!={'text','rgb'}:
        raise ValueError('expected public fields only')
    text=doc['text']
    raw=base64.b64decode(doc['rgb'],validate=True)
    n=256*256*3
    if len(raw)!=2*n:
        raise ValueError('expected two RGB images')
    front,wrist=raw[:n],raw[n:]
    key=sha256(b''.join(sha256(v).digest() for v in (text.encode(),front,wrist))).hexdigest()
    return dict(question=key,answer=decide(text,front,wrist))


if __name__=='__main__':
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line)),flush=True)
