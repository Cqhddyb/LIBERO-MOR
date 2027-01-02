"""A deliberately small RGB + noun router. This module receives no scene or robot state.

Fit: a JSON line of [requested noun, protected noun or null, signed chosen slot]
triples, then one packed 256x256 RGB8 frame per triple. Output is a private model.
Predict: the model, then a UTF-8 instruction line and one RGB8 frame. Run in a
fresh process. Use only trusted data; process isolation is not a security sandbox.
"""
from hashlib import sha256
import json
import re
import sys

SIZE = 256*256*3
SUFFIX = (' and lift it straight up by six centimeters hold it there for at least one second '
          'then lower it back to its original place release it and withdraw the hand without disturbing anything else')
PREFIX = 'grasp only the '


def check(ok):
    if not ok:
        raise ValueError('invalid role router input')


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')+b'\n'


def noun(x):
    check(type(x) is str and len(x)<=80 and re.fullmatch('[a-z]+(?: [a-z]+)*',x))
    return x


def requested(text):
    check(type(text) is str and text.startswith(PREFIX) and text.endswith(SUFFIX))
    return noun(text[len(PREFIX):-len(SUFFIX)])


def groups(rows):
    """Sufficient label inputs. A named bystander in a binary scene gets the opposite slot."""
    check(type(rows) is list and 2<=len(rows)<=256)
    by_name = {'*':[]}
    positive,protected = set(),set()
    for i,row in enumerate(rows):
        check(type(row) is list and len(row)==3)
        take,avoid,side = row
        check(type(side) is int and side in (-1,1))
        positive.add(noun(take))
        by_name['*'].append((i,side))
        by_name.setdefault(take,[]).append((i,side))
        if avoid is not None:
            protected.add(noun(avoid))
            by_name.setdefault(avoid,[]).append((i,-side))
    check(not positive & protected)
    for pairs in by_name.values():
        check(sum(s for i,s in pairs)==0)
    return by_name


def fit(rows,frames):
    import numpy as np
    g = groups(rows)
    check(len(frames)==len(rows) and all(type(b) is bytes and len(b)==SIZE for b in frames))
    x = np.frombuffer(b''.join(frames),np.uint8).reshape(len(rows),SIZE).astype(np.int32)
    meta,blobs = {},[]
    for key,train in sorted(g.items()):
        signed = np.zeros(SIZE,dtype=np.int32)
        total = np.zeros_like(signed)
        for i,y in train:
            signed += y*x[i]
            total += x[i]
        # n * (x - centre) dot (sum_positive - sum_negative). No floating-point rounding.
        offset = -int(total.astype(np.int64) @ signed.astype(np.int64))
        buf = (len(train)*signed).astype('<i4').tobytes()
        blobs.append(buf)
        meta[key] = [offset,sha256(buf).hexdigest()]
    return encode(meta)+b''.join(blobs)


def load(stream):
    import numpy as np
    line = stream.readline(65536)
    data = json.loads(line)
    check(type(data) is dict and '*' in data and encode(data)==line and len(data)<=513)
    heads = {}
    for name,(bias,pin) in sorted(data.items()):
        check(name=='*' or noun(name))
        raw = stream.read(SIZE*4)
        check(type(bias) is int and abs(bias)<2**55 and len(raw)==SIZE*4 and sha256(raw).hexdigest()==pin)
        heads[name] = (np.frombuffer(raw,dtype='<i4').astype(np.int64),bias)
    return heads


def predict(heads,text,front):
    import numpy as np
    word = requested(text)
    check(type(front) is bytes and len(front)==SIZE)
    w,b = heads.get(word,heads['*'])
    value = int(np.frombuffer(front,np.uint8).astype(np.int64) @ w)+b
    return dict(margin=value,side=1 if value>0 else -1)


def main(action,stream,out):
    if action=='fit':
        rows = json.loads(stream.readline(65536))
        groups(rows)
        frames = [stream.read(SIZE) for _ in rows]
        check(not stream.read(1))
        out.write(fit(rows,frames))
    elif action=='route':
        heads = load(stream)
        out.write(b'ready\n')
        out.flush()
        text = stream.readline(2048)
        check(text.endswith(b'\n'))
        answer = predict(heads,text[:-1].decode('utf-8'),stream.read(SIZE))
        check(not stream.read(1))
        out.write(encode(answer))
    else:
        raise ValueError('expected fit or route')


if __name__=='__main__':
    main(sys.argv[1],sys.stdin.buffer,sys.stdout.buffer)
