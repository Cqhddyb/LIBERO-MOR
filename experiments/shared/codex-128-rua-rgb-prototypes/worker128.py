"""An isolated six-line-interface baseline: one independent query per invocation.

No evaluation imports, file I/O, current commands, task tags or choice labels.
Inputs are two public RGB views and equally many examples per command.
"""
from __future__ import annotations

import base64
import json
import sys
import numpy as np

LABELS = ('plate','basket')


def require(ok):
    if not ok:
        raise ValueError('invalid RGB demonstration or query')


def tiles(data):
    require(type(data) is str and len(data)==524288)
    raw = base64.b64decode(data,validate=True)
    # camera, block y, pixel y, block x, pixel x, channel
    return np.frombuffer(raw,dtype=np.uint8).reshape(2,16,16,16,16,3).sum(axis=(2,4),dtype=np.int64)


def distances(query,demos):
    n = len(demos)//2
    result = {}
    for label in LABELS:
        views = [x for name,x in demos if name==label]
        require(len(views)==n)
        diff = n*query-np.stack(views).sum(axis=0,dtype=np.int64)
        result[label] = (diff*diff).sum(axis=(1,2,3),dtype=np.int64).tolist()
    return result


def predict(row):
    require(type(row) is dict and set(row)=={'rgb','examples'} and type(row['examples']) is list and
            len(row['examples']) in (2,4))
    seen = {row['rgb']}
    demos = []
    for item in row['examples']:
        require(type(item) is dict and set(item)=={'rgb','command'} and item['command'] in LABELS and
                item['rgb'] not in seen)
        seen.add(item['rgb'])
        demos.append((item['command'],tiles(item['rgb'])))
    query = tiles(row['rgb'])
    actual = distances(query,demos)
    swapped = distances(query,[(LABELS[1-LABELS.index(k)],v) for k,v in demos])
    require(actual==distances(query,demos[::-1]) and all(swapped[k]==actual[o] for k,o in zip(LABELS,LABELS[::-1])))
    return dict(actual=actual,swapped=swapped)


if __name__=='__main__':
    raw = sys.stdin.buffer.read(2700001)
    require(0<len(raw)<=2700000)
    data = json.loads(raw)
    require(json.dumps(data,sort_keys=True,separators=(',',':')).encode()==raw)
    print(json.dumps(predict(data),sort_keys=True,separators=(',',':')))
