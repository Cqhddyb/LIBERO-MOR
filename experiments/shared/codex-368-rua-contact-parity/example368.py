"""Produce a complete synthetic pair on black images using separate local interpreters."""
import argparse
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from host368 import N, contract, digest, interact, workers
from vla_diag_rua_path_parity import gate


def fixture():
    tape = b''.join(struct.pack('<7f', i/N, -.125, -0., .25, -.875, 0., (1 if i%2 else -1)) for i in range(N))
    plan = contract(dict(suite='synthetic', task_id=0, seed_index=0, init_state_id=0), digest('blank'), digest(tape))
    return plan, tape


def stub(plan, tape, side):
    n = 0
    frame = bytes(256*256*3)
    def capture(t):
        if t != n:
            raise ValueError('missing capture')
        return frame, 1  # synthetic clock marker, not real camera service
    def command(t, raw):
        nonlocal n
        if t != n or raw != tape[t*28:(t+1)*28]:
            raise ValueError('synthetic command drift')
        n += 1
        return bytes(raw)
    key = digest(['synthetic',side])
    with TemporaryDirectory() as folder, workers(Path(folder),key,tape) as procs:
        return interact(procs, plan, key, side, 'transport check only', tape, capture, command)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    out = parser.parse_args().out
    plan, tape = fixture()
    out.mkdir(exist_ok=False)
    (out/'plan.json').write_bytes(gate.canonical(plan)+b'\n')
    for side in ('direct','hybrid'):
        cell, _ = stub(plan,tape,side)
        (out/(side+'.json')).write_bytes(gate.canonical(cell)+b'\n')
    print(digest(plan))
