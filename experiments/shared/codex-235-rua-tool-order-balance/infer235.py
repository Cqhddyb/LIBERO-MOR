"""Isolated inference; no host metadata, condition labels, outcomes or past answers."""
import base64
from contextlib import redirect_stdout
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-232-rua-conditioned-delegation'))
import infer232 as small
from infer232 import protocol
from infer200 import need, sha

WORKERS = {'2b':small.worker, '8b':protocol.model}
SUFFIXES = ('HOLD, SWITCH or SAME.', 'SAME, HOLD or SWITCH.', 'SWITCH, SAME or HOLD.')


def profile(model):
    spec = (small if model=='2b' else protocol).profile()
    need(model in WORKERS, 'unknown model')
    for f in (Path(__file__),Path(small.__file__)):
        spec['sources'][f.name] = sha(f.read_bytes().replace(b'\r\n',b'\n'))
    return spec


def unpack(raw):
    if raw == small.worker.synthetic():
        return small.original_unpack(raw)
    doc = json.loads(raw)
    need(protocol.model.encode(doc)==raw and set(doc)=={'text','rgb'} and type(doc['text']) is str and
         doc['text'].startswith('A robot skill has returned control.') and doc['text'].endswith(SUFFIXES),
         'only the three new menus are permitted')
    views = base64.b64decode(doc['rgb'], validate=True)
    n = small.worker.SIZE
    need(len(views)==2*n, 'expected front and wrist')
    key = sha(b''.join(sha256(v).digest() for v in (doc['text'].encode(),views[:n],views[n:])))
    return 2,key,doc['text'],np.frombuffer(views,dtype=np.uint8).reshape(2,256,256,3)


def serve(model, weights, out, channel):
    worker, settings = WORKERS[model], profile(model)
    menu = (*worker.WORDS[:2],protocol.WORDS,worker.WORDS[3])
    with patch.multiple(worker, profile=lambda: settings, unpack=unpack, WORDS=menu, LIMITS=protocol.LIMITS):
        worker.serve(weights, out, channel)


if __name__ == '__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),channel)
