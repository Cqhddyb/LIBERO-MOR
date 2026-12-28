"""Minimal text + RGB worker example. Intentionally rejects every return; not a learned model."""
import base64
from hashlib import sha256
import json
import sys

size = 256*256*3
for line in sys.stdin.buffer:
    message = json.loads(line)
    pixels = base64.b64decode(message['rgb'],validate=True)
    if set(message)!={'text','rgb'} or len(pixels)!=2*size:
        raise ValueError('expected a task and two 256x256 RGB images')
    front,wrist = pixels[:size],pixels[size:]
    data = message['text'].encode(),front,wrist
    question = sha256(b''.join(sha256(x).digest() for x in data)).hexdigest()
    # Replace this constant with your own decision from text, front and wrist.
    print(json.dumps({'question':question,'answer':'REJECT'}),flush=True)
