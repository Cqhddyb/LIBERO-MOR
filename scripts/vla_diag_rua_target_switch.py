"""Small, deliberately non-semantic target-selection controls, standard library only.

The entire learned memory is an ordered table of supervised (sentence, depth,
delegation) examples. An unfamiliar instruction cannot convey any information
except its absence from this table. No camera extrinsics or object list are used.
"""
import base64
from hashlib import sha256
import json
import math
import re
import struct
import sys

VERSION = 'named-depth-nearest-and-exclude-v1'
PIXELS = struct.Struct('<9216f')
SIDES = ('negative','positive')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def digest(b):
    return sha256(b).hexdigest()


def packet(instruction,raw):
    return dict(instruction=instruction,depth=base64.b64encode(raw).decode())


def decode(row,train=False):
    keys = {'instruction','depth'}
    if train:
        keys.add('side')
        need(row.get('side') in SIDES,'action')
    need(type(row) is dict and set(row)==keys and isinstance(row['instruction'],str) and
         re.fullmatch('put the [a-z ]{1,60} in the wooden tray',row['instruction']),'input schema')
    raw = base64.b64decode(row['depth'],validate=True)
    need(len(raw)==PIXELS.size,'truncated depth')
    values = PIXELS.unpack(raw)
    need(all(math.isfinite(v) and v>=0 for v in values),'bad range')
    return values,digest(raw)


def fit(examples):
    need(type(examples) is list and len(examples)>0,'empty memory')
    values,images = zip(*(decode(e,True) for e in examples))
    need(len(set(images))==len(images),'repeated view')
    ledger = [[e['instruction'],h,e['side']] for e,h in zip(examples,images,strict=True)]
    return values,dict(version=VERSION,samples=ledger,weights=digest(encode([VERSION,ledger])))


def decide(memory,values,question):
    q,sensor = decode(question)
    text = question['instruction']
    rows = memory['samples']
    same = [i for i,r in enumerate(rows) if r[0]==text]
    take = same or range(len(rows))
    dist,i = min((math.fsum(abs(a-b) for a,b in zip(values[i],q,strict=True)),i) for i in take)
    side = rows[i][2]
    opposite = SIDES[1-SIDES.index(side)]
    return dict(weights=memory['weights'],query=digest(encode([text,sensor])),known=bool(same),
                nearest=i,l1=dist,copy=side,exclude=side if same else opposite)


if __name__=='__main__':
    raw = sys.stdin.buffer.read()
    task = json.loads(raw)
    need(raw==encode(task) and set(task) in ({'examples'},{'examples','question'}),'noncanonical envelope')
    values,model = fit(task['examples'])
    result = model if 'question' not in task else decide(model,values,task['question'])
    sys.stdout.buffer.write(encode(result))
