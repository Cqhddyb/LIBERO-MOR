"""Make a toy hand-back or act as a stateless, always-HOLD JSONL worker. Not a benchmark result."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys

SIZE = 256*256*3


def demo(folder):
    folder.mkdir(parents=True)
    rgb = []
    for color in (b'\x16\x72\x87',b'\xc6\x57\x44'):
        raw = color*(256*256)
        name = sha256(raw).hexdigest()
        rgb.append(name)
        with (folder/(name+'.rgb')).open('xb') as f:
            f.write(raw)
    trial = dict(motion=sha256(b'example-only').hexdigest(),instruction='put the cup on the plate',horizon=280,rgb=rgb)
    with (folder/'returns.json').open('x',encoding='utf8') as f:
        json.dump(dict(schema='rua-unlabelled-handbacks-v1',returns=[trial]),f,indent=2)


def worker():
    for raw in sys.stdin.buffer:
        obj = json.loads(raw)
        if set(obj)!={'rgb','text'}:
            raise ValueError('unexpected information in worker request')
        pixels = base64.b64decode(obj['rgb'],validate=True)
        if len(pixels)!=2*SIZE:
            raise ValueError('expected RGB256 front, then wrist')
        chunks = (obj['text'].encode('utf8'),pixels[:SIZE],pixels[SIZE:])
        question = sha256(b''.join(sha256(x).digest() for x in chunks)).hexdigest()
        # Replace only the decision rule with your model. Do not read host files or future outcomes.
        print(json.dumps(dict(question=question,answer='HOLD')),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--demo',type=Path)
    args = ap.parse_args()
    if args.demo is None:
        worker()
    else:
        demo(args.demo)
