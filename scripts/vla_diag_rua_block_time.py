"""Disconnected OSC temporal-fidelity controls. No inference, physics or robot connection."""
import argparse
import json
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vla_diag_rua_grip_mapping import changes, commitment, validate

# The first block is delegated. These are scheduled roles, not inferred decisions.
MODES = ('native', 'skill', 'direct', 'both')


def segments(size, width, mode):
    if type(width) is not int or not 1 <= width <= 20 or mode not in MODES:
        raise ValueError('unknown schedule')
    for block, start in enumerate(range(0, size, width)):
        writer = 'skill' if block % 2 == 0 else 'direct'
        yield slice(start, min(start + width, size)), writer, mode in (writer, 'both')


def transform(tape, width, mode):
    """Average only the executed prefix. Cursor, writer and gripper remain unchanged."""
    validate(tape)
    out = tape.copy(order='C')
    for sl, _, selected in segments(len(tape), width, mode):
        if selected:
            out[sl, :6] = np.mean(tape[sl, :6], axis=0, dtype=np.float64).astype('<f4')
    return out


def verify(tape, received, width, mode):
    """Check a separate recording using scalar sums and little-endian packing, including ±0."""
    validate(tape)
    validate(received)
    if tape.shape != received.shape or tape[:, 6].tobytes() != received[:, 6].tobytes():
        raise ValueError('length or gripper changed')
    counts = {'skill': 0, 'direct': 0}
    selected_rows = 0
    worst = 0.
    for sl, writer, selected in segments(len(tape), width, mode):
        x, y = tape[sl, :6], received[sl, :6]
        counts[writer] += 1
        if selected:
            selected_rows += len(x)
            # Use fixed left-to-right double additions, not Python's version-dependent sum.
            means = [0.0]*6
            for row in x:
                for k in range(6):
                    means[k] += float(row[k])
            means = [v/len(x) for v in means]
            expected = struct.pack('<6f', *means)*len(x)
            worst = max(worst, *(abs(a-float(b)) for a, b in zip(means, y[0])))
        else:
            expected = x.tobytes()
        if y.tobytes() != expected:
            raise ValueError('wrong scheduled writer, block mean or prefix at tick '+str(sl.start+1))
    delta = received[:, :6].astype(np.float64) - tape[:, :6]
    return dict(source=commitment(tape), commands=commitment(received), grip=commitment(received[:, 6]),
                axes=commitment(received[:, :6]), rows=len(tape), width=width, mode=mode, blocks=counts,
                selected_rows=selected_rows, last_width=(len(tape)-1) % width+1,
                max_abs=float(np.abs(delta).max()), max_mean_error=worst,
                bytes_changed=changes(np.any(tape.view('<u4') != received.view('<u4'), axis=1)),
                numeric=changes(np.any(delta != 0, axis=1)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tape', type=Path, help='executed [ticks,7] float32 .npy, not padded proposals')
    parser.add_argument('--width', type=int, required=True)
    parser.add_argument('--mode', choices=MODES, required=True)
    parser.add_argument('--received', type=Path, help='independent recording; omit for a preview only')
    args = parser.parse_args()
    original = np.load(args.tape, allow_pickle=False)
    actual = (transform(original, args.width, args.mode) if args.received is None
              else np.load(args.received, allow_pickle=False))
    print(json.dumps(dict(preview=args.received is None, **verify(original, actual, args.width, args.mode)),
                     sort_keys=True, allow_nan=False))
