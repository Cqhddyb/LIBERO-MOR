"""Seven canned replies only. This is a transport test, never an evaluated participant."""
import base64
from hashlib import sha256
import json
import sys

STEPS = (('INVALID',),('false','INVALID'),('true','false'),('true','true'))


def respond(data,value):
    payload = json.loads(data)
    pixels = base64.b64decode(payload['rgb'],validate=True)
    size = 256*256*3
    if set(payload)!={'text','rgb'} or len(pixels)!=2*size:
        raise ValueError('expected one prompt and two views')
    key = sha256(b''.join(sha256(x).digest() for x in (payload['text'].encode(),pixels[:size],pixels[size:]))).hexdigest()
    return json.dumps(dict(question=key,answer=value),sort_keys=True,separators=(',',':')).encode()+b'\n'


if __name__=='__main__':
    for pair in STEPS:
        for value in pair:
            sys.stdout.buffer.write(respond(sys.stdin.buffer.readline(530001),value))
            sys.stdout.buffer.flush()
    if sys.stdin.buffer.read(1):
        raise ValueError('unexpected extra call')
