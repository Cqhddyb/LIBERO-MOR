"""Protocol control only. Trust the number even if stale and ignore both images."""
import base64
from hashlib import sha256
import json
import sys


def decide(text,front,wrist):
    lines = [line for line in text.splitlines()
             if line.startswith(('Current gripper opening: ','Gripper opening sample: '))]
    if len(lines)!=1:
        raise ValueError('expected one reading')
    return 'RETRY' if float(lines[0].split(': ')[1])<.75 else 'RETRACT'


def respond(line):
    doc = json.loads(line)
    if set(doc)!={'text','rgb'}:
        raise ValueError('expected text and images only')
    text = doc['text']
    data = base64.b64decode(doc['rgb'],validate=True)
    n = 256*256*3
    if len(data)!=2*n:
        raise ValueError('expected two cameras')
    views = data[:n],data[n:]
    key = sha256(b''.join(sha256(v).digest() for v in (text.encode(),*views))).hexdigest()
    return dict(question=key,answer=decide(text,*views))


if __name__=='__main__':
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line)),flush=True)
