"""Four labelled RGB pairs followed by one unlabelled pair. No simulator or benchmark imports."""
import json
import sys

import numpy as np

PAIR=2*256*256*3


def predict(raw):
    if len(raw)!=4+5*PAIR or sorted(raw[:4])!=[0,0,1,1]:
        raise ValueError('expected four balanced label bytes and five raw pairs')
    if len({raw[4+i*PAIR:4+(i+1)*PAIR] for i in range(5)})!=5:
        raise ValueError('repeated example or query')
    labels=np.frombuffer(raw[:4],dtype=np.uint8)
    data=np.frombuffer(raw[4:],dtype=np.uint8).reshape(5,2,16,16,16,16,3)
    tiles=data.sum((3,5),dtype=np.int64)
    def distances(names):
        out=[]
        for i in (0,1):
            diff=2*tiles[-1]-tiles[:4][names==i].sum(0)
            out.append((diff*diff).sum((1,2,3)).tolist())
        return out
    return dict(actual=distances(labels),reversed=distances(1-labels))


if __name__=='__main__':
    print(json.dumps(predict(sys.stdin.buffer.read(5+5*PAIR)),sort_keys=True,separators=(',',':')))
