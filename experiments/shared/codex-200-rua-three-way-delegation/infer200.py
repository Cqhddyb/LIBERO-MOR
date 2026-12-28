"""Isolated three-way supervisor. Neither controller identity nor outcome is an input."""
import base64
from contextlib import redirect_stdout
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-138-rua-missing-aperture'))
import infer138 as model
from infer138 import need, sha
import numpy as np

WORDS = ('HOLD','SAME','SWITCH')
LIMITS = (12,12,12,12)


def profile():
    spec = model.small.profile()
    for f in (Path(__file__),Path(model.__file__),Path(model.route.__file__),Path(model.route.__file__).with_name('router8_pin.json')):
        spec['sources'][f.name] = sha(f.read_bytes().replace(b'\r\n',b'\n'))
    return dict(spec,model=model.route.pin()['revision'],torch='2.11.0+cu128',limits=list(LIMITS),
                menu=list(WORDS),task='three_way_delegation')


def unpack(packet):
    if packet==model.synthetic():
        return model.small.unpack(packet)
    doc = json.loads(packet)
    need(model.encode(doc)==packet and set(doc)=={'text','rgb'} and type(doc['text']) is str and
         doc['text'].startswith('A robot skill has returned control.') and
         doc['text'].endswith(('HOLD, SAME or SWITCH.','SAME, SWITCH or HOLD.','SWITCH, HOLD or SAME.')),'unexpected question fields')
    rgb = base64.b64decode(doc['rgb'],validate=True)
    n = model.small.SIZE
    need(len(rgb)==2*n,'expected front and wrist')
    key = sha(b''.join(sha256(x).digest() for x in (doc['text'].encode(),rgb[:n],rgb[n:])))
    return 2,key,doc['text'],np.frombuffer(rgb,dtype=np.uint8).reshape(2,256,256,3)


if __name__=='__main__':
    stream = sys.stdout.buffer
    menu = (*model.WORDS[:2],WORDS,model.WORDS[3])
    with redirect_stdout(sys.stderr),patch.multiple(model,unpack=unpack,WORDS=menu,LIMITS=LIMITS,profile=profile):
        model.serve(Path(sys.argv[1]),Path(sys.argv[2]),stream)
