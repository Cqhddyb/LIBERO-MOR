"""Standalone 8B worker, only six tool orderings. No access to labels or a smaller model's decisions."""
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-235-rua-tool-order-balance'))
import infer235 as previous
from infer235 import protocol, sha

worker = protocol.model


def profile():
    config = previous.profile('8b')
    code = Path(__file__)
    config['sources'][code.name] = sha(code.read_bytes().replace(b'\r\n',b'\n'))
    return config


def unpack(packet):
    if packet==worker.synthetic():
        return previous.small.original_unpack(packet)
    text = json.loads(packet)['text']
    return (previous.unpack if text.endswith(previous.SUFFIXES) else protocol.unpack)(packet)


def serve(weights,out,channel):
    settings = profile()
    vocab = (*worker.WORDS[:2],protocol.WORDS,worker.WORDS[3])
    with patch.multiple(worker,profile=lambda:settings,unpack=unpack,WORDS=vocab,LIMITS=protocol.LIMITS):
        worker.serve(weights,out,channel)


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),channel)
