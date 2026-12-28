"""Wiring fixture only. Always echo the first displayed action; ignore both images."""
import base64
import hashlib
import json
import sys

for line in sys.stdin.buffer:
    data = json.loads(line)
    raw = base64.b64decode(data['rgb'],validate=True)
    text = data['text']
    n = 256*256*3
    if set(data)!={'text','rgb'} or len(raw)!=2*n:
        raise ValueError('wrong input')
    digest = hashlib.sha256(b''.join(hashlib.sha256(x).digest() for x in
                                     (text.encode(),raw[:n],raw[n:]))).hexdigest()
    print(json.dumps(dict(question=digest,answer=text.rsplit(': ',1)[-1].split(',')[0])),flush=True)
