"""Frozen two-view 2B process. Stdin never contains the source skill or an evaluator label."""
import base64
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-137-rua-tree-real-worker'))
import infer137 as base
from infer137 import encode, need, sha

WORDS = ('CONTINUE','WITHDRAW')
LIMITS = (12,12,12,12)
_decode = base.unpack


def profile():
    spec = base.profile()
    spec['sources'][Path(__file__).name] = sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))
    return dict(spec,task='visual-interrupt',limits=list(LIMITS),menu=list(WORDS))


def unpack(packet):
    if packet==base.synthetic():
        return _decode(packet)
    data = json.loads(packet)
    need(encode(data)==packet and set(data)=={'text','rgb'},'wrong schema')
    text = data['text']
    need(text.startswith('A robot has handed control back to you during a push.'),'wrong task')
    rgb = base64.b64decode(data['rgb'],validate=True)
    n = base.SIZE
    need(len(rgb)==2*n,'two RGB images required')
    key = sha(b''.join(bytes.fromhex(sha(v)) for v in (text.encode(),rgb[:n],rgb[n:])))
    return 2,key,text,np.frombuffer(rgb,dtype=np.uint8).reshape(2,256,256,3)


def serve(weights,out,channel):
    spec = profile()
    menu = (*base.WORDS[:2],WORDS,base.WORDS[3])
    with patch.multiple(base,unpack=unpack,WORDS=menu,LIMITS=LIMITS,profile=lambda:spec):
        base.serve(weights,out,channel)


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),channel)
