"""Transport fixture only. Always name the box and continue. No evaluation metadata."""
import base64
from hashlib import sha256
import json
import sys

size = 256*256*3
for line in sys.stdin.buffer:
    data = json.loads(line)
    raw = base64.b64decode(data['rgb'],validate=True)
    text = data['text']
    if set(data)!={'text','rgb'} or len(raw)!=2*size:
        raise ValueError('unrecognized input')
    identifying = 'BOX for' in text and 'CAN for' in text
    acting = 'CONTINUE to' in text and 'WITHDRAW to' in text
    if identifying==acting:
        raise ValueError('unknown menu')
    key = sha256(b''.join(sha256(v).digest() for v in (text.encode(),raw[:size],raw[size:]))).hexdigest()
    print(json.dumps(dict(question=key,answer='BOX' if identifying else 'CONTINUE')),flush=True)
