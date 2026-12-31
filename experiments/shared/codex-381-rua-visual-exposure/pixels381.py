"""Image-only distance server. No names, task metadata, labels, file paths, or policy responses."""
from hashlib import sha256
import json
import sys

SIZE = 256*256*3
VIEWS = ('before', 'current', 'difference')
MAX_DISTANCE = (64*64*3)*(16*255*2)**2


def need(ok):
    if not ok:
        raise ValueError('invalid pixel stream')


def sha(b):
    return sha256(b).hexdigest()


def features(before,current):
    import numpy as np
    def blocks(data):
        need(type(data) is bytes and len(data)==SIZE)
        x = np.frombuffer(data,dtype='u1').reshape(64,4,64,4,3)
        return x.sum(axis=(1,3),dtype=np.int32).reshape(-1)
    a,b = blocks(before),blocks(current)
    return np.stack((a,b,b-a)).astype('<i4')


def nearest(distances,labels):
    need(type(distances) is list and type(labels) is list and len(labels)==len(distances)>0 and
         all(type(v) is int and 0<=v<=MAX_DISTANCE for v in distances) and all(type(v) is bool for v in labels))
    best = min(distances)
    neighbors = [n for n,d in enumerate(distances) if d==best]
    votes = sum(labels[n] for n in neighbors)
    return dict(nearest=neighbors,positive=votes,redirect=2*votes>len(neighbors))


def compare(bank, query):
    import numpy as np
    need(bank.dtype==query.dtype==np.dtype('<i4') and bank.shape==(len(bank),3,12288) and
         query.shape==(3,12288))
    delta = bank-query
    need(np.abs(delta).max()<=8160)
    return (delta*delta).sum(axis=2,dtype=np.int64).T.tolist()


def serve():
    import os
    import numpy as np
    need(sys.flags.isolated and sys.flags.dont_write_bytecode and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and
         not {'torch','mujoco','robosuite','libero'}&set(sys.modules))
    inp = sys.stdin.buffer
    def emit(d):
        sys.stdout.buffer.write(json.dumps(d,sort_keys=True,separators=(',',':')).encode()+b'\n')
        sys.stdout.buffer.flush()
    def pair():
        x,y = inp.read(SIZE),inp.read(SIZE)
        a = features(x,y)
        return a,[sha(x),sha(y)],sha(a.tobytes())
    n = int.from_bytes(inp.read(2),'little')
    need(0<n<=96 and n%6==0)
    training = [pair() for _ in range(n)]
    bank = np.stack([x[0] for x in training])
    emit(dict(pairs=[x[1] for x in training],features=[x[2] for x in training],bank=sha(bank.tobytes())))
    while marker := inp.read(1):
        need(marker==b'Q')
        x,rgb,digest = pair()
        emit(dict(pair=rgb,features=digest,distances=compare(bank,x)))


if __name__=='__main__':
    serve()
