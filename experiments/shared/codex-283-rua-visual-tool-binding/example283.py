"""Minimal sample participant: ignores both images, always replies A. Not a learned agent."""
import base64
from hashlib import sha256
import json
import sys


def decide(text,front,wrist):
    return 'A'


if __name__=='__main__':
    for line in sys.stdin.buffer:
        obj = json.loads(line)
        data = base64.b64decode(obj['rgb'],validate=True)
        n = 256*256*3
        if set(obj)!={'text','rgb'} or len(data)!=2*n:
            raise ValueError('invalid input')
        text,front,wrist = obj['text'],data[:n],data[n:]
        key = sha256(b''.join(sha256(x).digest() for x in (text.encode(),front,wrist))).hexdigest()
        print(json.dumps(dict(question=key,answer=decide(text,front,wrist))),flush=True)
