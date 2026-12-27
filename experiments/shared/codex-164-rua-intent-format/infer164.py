"""Isolated worker adapter. Only extend the response vocabulary, never repair an answer."""
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/name) for name in ('codex-137-rua-tree-real-worker','codex-138-rua-missing-aperture')]
VOCAB = ('A','B','RETRY','RETRACT')


def engine(model):
    if model == '2b':
        import infer137 as peer
    elif model == '8b':
        import infer138 as peer
    else:
        raise ValueError('unexpected planner')
    return peer


def profile(model):
    result = engine(model).profile()
    result['sources']['infer164.py'] = sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return dict(result,raw_menu=list(VOCAB))


def serve(model,weights,out,channel):
    peer = engine(model)
    settings = profile(model)
    menu = (*peer.WORDS[:2],VOCAB,peer.WORDS[3])
    with patch.object(peer,'WORDS',menu), patch.object(peer,'profile',lambda:settings):
        peer.serve(weights,out,channel)


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),channel)
