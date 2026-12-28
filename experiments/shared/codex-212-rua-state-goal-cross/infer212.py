"""Offline two-camera decision worker. Receives only RGB and a request, never evaluator data."""
from contextlib import redirect_stdout
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-138-rua-missing-aperture'))
import infer138 as big
from infer138 import need, sha, small

MODELS = ('2b','8b')
WORDS = ('ACCEPT','REJECT')
LIMITS = (12,12,12,12)
_decode = small.unpack


def profile(model):
    need(model in MODELS,'unexpected checkpoint')
    settings = big.profile()
    if model=='2b':
        s = small.profile()
        settings.update(model=s['model'],torch=s['torch'])
    settings['sources'][Path(__file__).name] = sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))
    return dict(settings,task='state-goal-cross',limits=list(LIMITS),menu=list(WORDS))


def unpack(data):
    stage,key,text,rgb = _decode(data)
    if stage==0:
        need(data==big.synthetic(),'unexpected warmup')
        return stage,key,text,rgb
    need(stage==3 and text.startswith('A robot skill has returned control.') and
         'Requested state of the stove:' in text,'unexpected question')
    return 2,key,text,rgb


def serve(model,weights,out,channel):
    settings = profile(model)
    worker = big if model=='8b' else small
    menu = (*worker.WORDS[:2],WORDS,worker.WORDS[3])
    with patch.multiple(worker,unpack=unpack,WORDS=menu,LIMITS=LIMITS,profile=lambda:settings):
        worker.serve(weights,out,channel)


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),channel)
