"""Data-only 8B adapter. The worker receives no pair IDs, status flags or policy identities."""
from contextlib import redirect_stdout
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-138-rua-missing-aperture'))
import infer138 as model
from infer138 import need, sha

WORDS = ('ACCEPT','REJECT')
LIMITS = (12,12,12,12)


def profile():
    settings = model.small.profile()
    for path in (Path(__file__),Path(model.__file__),Path(model.route.__file__),Path(model.route.__file__).with_name('router8_pin.json')):
        settings['sources'][path.name] = sha(path.read_bytes().replace(b'\r\n',b'\n'))
    return dict(settings,model=model.route.pin()['revision'],torch='2.11.0+cu128',
                limits=list(LIMITS),menu=list(WORDS),task='return_check')


def unpack(data):
    # Slot 2 is the generic bounded-choice channel in the legacy worker, not the task phase.
    stage,key,text,rgb = model.small.unpack(data)
    if stage==0:
        need(data==model.synthetic(),'unexpected warmup')
        return stage,key,text,rgb
    need(stage==3 and text.startswith('A robot skill has returned control.'),'not a terminal decision')
    return 2,key,text,rgb


def serve(weights,out,stream):
    menu = (*model.WORDS[:2],WORDS,model.WORDS[3])
    with patch.multiple(model,unpack=unpack,WORDS=menu,LIMITS=LIMITS,profile=profile):
        model.serve(weights,out,stream)


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),channel)
