"""Synthetic menu-position control: always emits A. No weights or task labels."""
from hashlib import sha256
import json
import sys

for line in sys.stdin.buffer:
    packet = json.loads(line)
    if set(packet)!={'text'}:
        raise ValueError('expected a text-only question')
    print(json.dumps(dict(question=sha256(packet['text'].encode()).hexdigest(),answer='A')),flush=True)
