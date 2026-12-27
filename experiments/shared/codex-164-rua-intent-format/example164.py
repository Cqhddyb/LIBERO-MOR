"""JSONL example, deliberately picks the first menu entry. Not a task-solving policy."""
import base64
from hashlib import sha256
import json
import sys


def decide(text,front,wrist):
    # Replace this rule with your model; front and wrist are uncompressed RGB bytes.
    if text.endswith('Answer with the button letter only.'):
        return 'A'
    # The first action is the third line from the end in both versions.
    return text.splitlines()[-3].split(':',1)[0].split(' | ')[-1]


def respond(line):
    doc=json.loads(line)
    if set(doc)!={'text','rgb'}:
        raise ValueError('public packets only')
    text=doc['text']
    pixels=base64.b64decode(doc['rgb'],validate=True)
    n=256*256*3
    if len(pixels)!=2*n:
        raise ValueError('expected two RGB images')
    front,wrist=pixels[:n],pixels[n:]
    key=sha256(b''.join(sha256(v).digest() for v in (text.encode(),front,wrist))).hexdigest()
    return dict(question=key,answer=decide(text,front,wrist))


if __name__=='__main__':
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line)),flush=True)
