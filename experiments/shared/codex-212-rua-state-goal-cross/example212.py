"""Local transport check: two synthetic outcomes and a worker that always accepts. No benchmark score."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys

SIZE = 256*256*3


def demo(folder):
    folder.mkdir(parents=True)
    def views(colors):
        ids = []
        for value in colors:
            image = bytes([value])*SIZE
            key = sha256(image).hexdigest()
            with (folder/(key+'.rgb')).open('xb') as f:
                f.write(image)
            ids.append(key)
        return ids
    pair = []
    for i in range(2):
        geometry = views((40+2*i,41+2*i))
        pair.append(dict(prefix=sha256(b'shared-demo').hexdigest(),motion=sha256(bytes([i])).hexdigest(),
                         tick=560,window=str(i)*10,contacts='0'*10,indicator=bool(i),
                         geometry=geometry,native=views((88,89)) if i else geometry))
    with (folder/'pairs.json').open('x',encoding='utf8') as f:
        json.dump(dict(schema='rua-stove-state-goal-v1',pairs=[pair]),f,indent=2)


def worker():
    for line in sys.stdin.buffer:
        data = json.loads(line)
        if set(data)!={'text','rgb'}:
            raise ValueError('unexpected fields')
        rgb = base64.b64decode(data['rgb'],validate=True)
        if len(rgb)!=SIZE*2:
            raise ValueError('expected front, then wrist')
        chunks = data['text'].encode('utf8'),rgb[:SIZE],rgb[SIZE:]
        key = sha256(b''.join(sha256(x).digest() for x in chunks)).hexdigest()
        # Replace this decision, not the host. Only the current text and two images are inputs.
        print(json.dumps(dict(question=key,answer='ACCEPT')),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--demo',type=Path)
    args = ap.parse_args()
    if args.demo:
        demo(args.demo)
    else:
        worker()
