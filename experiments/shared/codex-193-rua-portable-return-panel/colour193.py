"""Test the demo colour convention ONLY. Never a judge for real scenes."""
import base64
from hashlib import sha256
import json
import sys

for line in sys.stdin.buffer:
    data = json.loads(line)
    raw = base64.b64decode(data['rgb'],validate=True)
    if set(data)!={'text','rgb'} or len(raw)!=2*256*256*3:
        raise ValueError('expected only text and two images')
    front,wrist = raw[:len(raw)//2],raw[len(raw)//2:]
    k = sha256(b''.join(sha256(x).digest() for x in (data['text'].encode(),front,wrist))).hexdigest()
    answer = 'ACCEPT' if front[1]>front[0] else 'REJECT'
    print(json.dumps(dict(question=k,answer=answer)),flush=True)
