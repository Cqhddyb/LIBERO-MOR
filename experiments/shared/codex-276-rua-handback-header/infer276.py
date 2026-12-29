"""Use the original isolated 8B decoder for new hand-back headers only."""
from contextlib import redirect_stdout
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-275-rua-clarify-destination')]
import infer275 as parent
from infer275 import core, GATE, need, sha, pin

HEADERS = {'past':'A single clarification was available before placement.',
           'returned':'The placement skill has returned control to you.'}


def profile():
    spec = parent.profile()
    spec['sources'][Path(__file__).name] = sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))
    return dict(spec,headers=HEADERS)


def unpack(packet):
    stage,key,text,rgb = core.unpack(packet)
    if packet!=core.synthetic():
        need(stage==2 and text.splitlines()[0] in HEADERS.values() and
             text.count('Historical placement motion: ')==1 and
             '"control_owner_at_return":"direct"' in text and '"outcome":"unverified"' in text,
             'unexpected hand-back request')
    return stage,key,text,rgb


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        core.serve(Path(sys.argv[1]),Path(sys.argv[2]),channel,profile(),parent.model.verify_8b,unpack)
