"""Transport fixture ONLY. Echo archived decisions by visible bytes; never report as an agent."""
import base64
import hashlib
import json
from pathlib import Path
import sys


def digest(raw):
    return hashlib.sha256(raw).digest()


def respond(packet,answers):
    q = json.loads(packet)
    if set(q)!={'text','rgb'}:
        raise ValueError('unexpected metadata')
    raw = base64.b64decode(q['rgb'],validate=True)
    n = 256*256*3
    if len(raw)!=2*n:
        raise ValueError('wrong frame count')
    key = digest(digest(q['text'].encode())+digest(raw[:n])+digest(raw[n:])).hex()
    return dict(question=key,answer=answers.pop(key))


if __name__=='__main__':
    path, = sys.argv[1:]
    answers = json.loads(Path(path).read_bytes())
    for line in sys.stdin.buffer:
        print(json.dumps(respond(line,answers)),flush=True)
    if answers:
        raise ValueError('missing messages')
