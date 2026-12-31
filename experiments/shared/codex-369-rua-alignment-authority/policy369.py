"""Two one-look controllers. No simulator, request identifier, split or geometry input."""
import base64
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

TARGETS = ['butter','chocolate pudding','cream cheese','black bowl']
SIZE = 256*256*3
SPAN = 280*7*4
CUE = ('Find the object the user wants to MOVE, not the reference object. '
       'The robot base is at the back of the table, at the top of this image. '
       'Ignore the mug. Relative to the reference object, where is the center of the object to move?\n'
       'A: left and higher in the image (nearer the robot)\n'
       'B: left and lower in the image (nearer the camera)\n'
       'C: right and higher in the image (nearer the robot)\n'
       'D: right and lower in the image (nearer the camera)\n'
       'User: {}\nAnswer with the single letter A, B, C or D.')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def enc(o):
    return json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')


def sha(b):
    return sha256(b).hexdigest()


def packet(text,rgb):
    need(type(rgb) is bytes and len(rgb)==SIZE and text.isascii() and '\n' not in text,'bad input')
    return text.encode('ascii')+b'\n'+rgb


def parse(data):
    raw,rgb = data.split(b'\n',1)
    text = raw.decode('ascii')
    need(packet(text,rgb)==data and text.startswith('slide only the ') and len(raw)<512,'bad framing')
    target = text.removeprefix('slide only the ').split(' without lifting it ',1)[0]
    return TARGETS.index(target),text,rgb


def choice(logits):
    need(type(logits) is list and len(logits)==4 and all(type(v) is float and math.isfinite(v) for v in logits),
         'invalid selection scores')
    first,second = sorted(logits,reverse=True)[:2]
    return logits.index(first),first-second


def features(rgb):
    """Fixed 4x pool, local contrast. No background frame from the test surface."""
    import numpy as np
    x = np.frombuffer(rgb,dtype='u1').reshape(64,4,64,4,3).mean(axis=(1,3))
    a = np.pad(x,((2,2),(2,2),(0,0)),mode='edge')
    blur = sum(a[i:i+64,j:j+64] for i in range(5) for j in range(5))/25
    return (x-blur).reshape(-1)


def distances(rgb,templates):
    import numpy as np
    error = templates-features(rgb)
    return (-np.square(error).mean(axis=1)).tolist()


def reply(data,logits,bank,ns,**meta):
    target,_,_ = parse(data)
    pick,margin = choice(logits)
    need(len(bank)==16*SPAN,'incorrect actuator head')
    h = target*4+pick
    tape = bank[h*SPAN:(h+1)*SPAN]
    return dict(packet=sha(data),logits=logits,head=h,margin=margin,compute_ns=ns,commands=sha(tape),
                plan=base64.b64encode(tape).decode(),**meta)


def withdraw(z):
    """The delegate quotes a bounded option. Observe only public TCP height in um."""
    t = len(z)-1
    if t>=255:
        return 'cap'
    if t>=223 and z[t]-min(z[180:])>=100000:
        return 'rise'
    return None


def serve_skill(path):
    from time import perf_counter_ns as now
    import numpy as np
    bank = (path/'motor.bin').read_bytes()
    templates = np.frombuffer((path/'centroids.bin').read_bytes(),dtype='<f8').reshape(4,4,-1)
    print(enc(dict(motor=sha(bank),centroids=sha(templates.tobytes()))).decode(),flush=True)
    while first := sys.stdin.buffer.readline(513):
        data = first+sys.stdin.buffer.read(SIZE)
        target,_,rgb = parse(data)
        start = now()
        logits = distances(rgb,templates[target])
        print(enc(reply(data,logits,bank,now()-start)).decode(),flush=True)


if __name__=='__main__':
    serve_skill(Path(sys.argv[1]))
