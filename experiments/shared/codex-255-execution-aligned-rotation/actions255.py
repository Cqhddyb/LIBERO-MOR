"""Audit private, allowlisted training actions only. No simulator, torch or image access."""
import ast
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct
import sys


def check(ok):
    if not ok:
        raise ValueError('training material mismatch')


def action_check(raw):
    check(raw[:8] == b'\x93NUMPY\x01\x00')
    start = 10 + int.from_bytes(raw[8:10], 'little')
    check(10 < start <= 4096 and len(raw) == start + 235 * 56)
    check(ast.literal_eval(raw[10:start].decode('ascii').strip()) ==
          {'descr': '<f8', 'fortran_order': False, 'shape': (235, 7)})
    signs = []
    for action in struct.iter_unpack('<7d', raw[start:]):
        check(all(math.isfinite(x) and abs(x) <= 1 for x in action))
        signs.append(action[-1])
    check(signs == [-1.] * 65 + [1.] * 122 + [-1.] * 48)
    return [i for i in range(1, len(signs)) if signs[i] != signs[i-1]]


def walk(root, manifest):
    check(root.resolve(strict=True) == root and root.is_dir())
    check(type(manifest) is dict and len(manifest) == 120)
    results = []
    for name, pin in sorted(manifest.items()):
        check(re.fullmatch(r'[012]-[23][0-9]-(original|swapped)-[AB]', name))
        check(re.fullmatch(r'[0-9a-f]{64}', pin))
        path = root / name / 'action.npy'
        check(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size < 18000)
        raw = path.read_bytes()
        check(sha256(raw).hexdigest() == pin)
        results.append([name, pin, action_check(raw)])
    return dict(files=len(results), ticks=235*len(results), transitions=2*len(results),
                binding=sha256(json.dumps(results, separators=(',', ':')).encode()).hexdigest())


if __name__ == '__main__':
    print(json.dumps(walk(Path(sys.argv[1]), json.load(sys.stdin)), sort_keys=True))
