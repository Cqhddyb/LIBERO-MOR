"""Two-camera, single-turn Qwen3-VL workers. No skill labels or task information in the process."""
import base64
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-138-rua-missing-aperture'))
import infer138 as big
from infer138 import need,sha,small,encode

MODELS = ('2b','8b')
NAMES = ('BOX','CAN')
ACTS = ('CONTINUE','WITHDRAW')
ASK = ('The robot is partway through pushing one package. The two images show the scene and the wrist view. '
       'Which package is the gripper pushing? Reply with exactly one word: BOX for the cardboard box '
       'or CAN for the soup can.')
_decode = small.unpack


def profile(model):
    need(model in MODELS,'unknown model')
    doc = big.profile()
    if model=='2b':
        old = small.profile()
        doc.update(model=old['model'],torch=old['torch'])
    doc['sources'][Path(__file__).name] = sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))
    return dict(doc,task='name-or-act',limits=[12]*4,report=ASK,menus=[list(NAMES),list(ACTS)])


def unpack(buf):
    if buf==small.synthetic():
        return _decode(buf)
    d = json.loads(buf)
    need(encode(d)==buf and set(d)=={'text','rgb'},'bad input')
    text = d['text']
    need(text==ASK or text.startswith('A robot has handed control back to you during a push.'),'unknown question')
    raw = base64.b64decode(d['rgb'],validate=True)
    n = small.SIZE
    need(len(raw)==2*n,'two RGB arrays required')
    key = sha(b''.join(bytes.fromhex(sha(v)) for v in (text.encode(),raw[:n],raw[n:])))
    return (2 if text==ASK else 3),key,text,np.frombuffer(raw,dtype=np.uint8).reshape(2,256,256,3)


def serve(model,weights,out,channel):
    spec = profile(model)
    impl = small if model=='2b' else big
    menus = (*impl.WORDS[:2],NAMES,ACTS)
    with patch.multiple(impl,profile=lambda:spec,unpack=unpack,WORDS=menus,LIMITS=(12,)*4):
        impl.serve(weights,out,channel)


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),channel)
