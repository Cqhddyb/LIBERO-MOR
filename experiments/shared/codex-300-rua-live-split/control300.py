"""Constant answers for communication control. No policy, controller, label or physics imports."""
import base64
from hashlib import sha256
import json
import sys


def response(packet,combo):
    request = json.loads(packet)
    if set(request)!={'text','rgb'} or combo not in ('00','01','10','11'):
        raise ValueError('unexpected packet or control')
    user = request['text']
    rgb = base64.b64decode(request['rgb'],validate=True)
    n = 256*256*3
    tags = ['Set the tool argument '+k+'.' in user for k in ('retry_first','second_to_basket')]
    if sum(tags)!=1 or len(rgb)!=2*n:
        raise ValueError('unexpected request')
    key = sha256(b''.join(sha256(v).digest() for v in (user.encode(),rgb[:n],rgb[n:]))).hexdigest()
    value = 'true' if combo[tags.index(True)]=='1' else 'false'
    return json.dumps(dict(question=key,answer=value),sort_keys=True,separators=(',',':')).encode()+b'\n'


if __name__=='__main__':
    while line := sys.stdin.buffer.readline(530001):
        sys.stdout.buffer.write(response(line,sys.argv[1]))
        sys.stdout.buffer.flush()
