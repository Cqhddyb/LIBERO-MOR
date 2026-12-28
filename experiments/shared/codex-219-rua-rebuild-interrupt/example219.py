"""Transport-only selector: always finishes the push. Not a policy baseline."""
import base64
from hashlib import sha256
import json
import sys

SIZE = 256*256*3
for line in sys.stdin.buffer:
    data = json.loads(line)
    rgb = base64.b64decode(data['rgb'],validate=True)
    if set(data)!={'text','rgb'} or len(rgb)!=2*SIZE:
        raise ValueError('expected a text request and two RGB images')
    inputs = (data['text'].encode(),rgb[:SIZE],rgb[SIZE:])
    key = sha256(b''.join(sha256(v).digest() for v in inputs)).hexdigest()
    print(json.dumps({'question':key,'answer':'CONTINUE'}),flush=True)
