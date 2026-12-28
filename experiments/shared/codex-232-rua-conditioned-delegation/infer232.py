"""Offline 2B worker for the existing three-way hand-back protocol. No evaluator imports."""
from contextlib import redirect_stdout
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-200-rua-three-way-delegation'))
import infer200 as protocol

worker = protocol.model.small
original_unpack = worker.unpack


def profile():
    spec = protocol.profile()
    base = worker.profile()
    spec.update(model=base['model'], torch=base['torch'])
    code = Path(__file__)
    spec['sources'][code.name] = protocol.sha(code.read_bytes().replace(b'\r\n', b'\n'))
    return spec


def unpack(raw):
    if raw == worker.synthetic():
        return original_unpack(raw)
    return protocol.unpack(raw)


def serve(weights, out, channel):
    spec = profile()
    menu = (*worker.WORDS[:2], protocol.WORDS, worker.WORDS[3])
    with patch.multiple(worker, profile=lambda: spec, unpack=unpack, WORDS=menu, LIMITS=protocol.LIMITS):
        worker.serve(weights, out, channel)


if __name__ == '__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]), Path(sys.argv[2]), channel)
