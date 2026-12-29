"""Prepare a single, pinned worker dialogue; audit its paired replies without calling a policy.

The transport has no response IDs. Only use it with one trusted, ordered worker,
one outstanding call at a time, and a separate record of which packets were sent.
Neither the manifest nor an accepted response authenticates a real device.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import read_inputs260 as inputs
from read_inputs260 import canonical, require, unique

WORKER = '4b6b5d205d0334bbcd78fb99c6361d07f5a0a918d132a3b473b79a3fc1dc62af'
HOST = 'efc5f21c108dc5529cc8a82f0e1344bc9217a88d729ec4c3f0e823126c6183db'
ADAPTER = '1b88be22c956364185cf6e014a598f55ed0b7af9c7fe86d2f36f6819b265f4fc'
WEIGHTS = '0f028af0d1e4c9490ebf74d5ad48277618806d613e8f896817c8342a65a4f6b5'
SOURCE = '7d80b88ec257cf505f7544d2881c7f877f8d512c0d4a6cf41b944aebf467082e'
STREAM = '10facff962ba36b027ce6cef6eed0e70005b055b390b9980d49eeef34346b99c'
INTERFACE = dict(name='DB-CogACT-LIBERO-external', horizon=16, wrist=False, uses_proprio=False,
                 uses_language=True, revision=WEIGHTS)
RESET = b'{"op":"reset"}\n'
GROUPS = {'translation': range(3), 'rotation': range(3, 6), 'gripper': range(6, 7)}


def digest(blob):
    return sha256(blob).hexdigest()


def pin(obj):
    return digest(canonical(obj))


def load(name):
    return json.loads((HERE / name).read_bytes(), object_pairs_hook=unique)


def spec():
    scripts = HERE.parents[2] / 'scripts'
    for file, expected in ((scripts / 'vla_diag_worker.py', WORKER), (scripts / 'vla_diag.py', HOST),
                           (HERE / 'cogact_external.py', ADAPTER)):
        require(digest(file.read_bytes().replace(b'\r\n', b'\n')) == expected, 'changed protocol or adapter')
    prereq, receipt = load('input-plan.json'), load('inputs.json')
    inputs.check(prereq, receipt)
    media = load('media.json')
    require(pin(media['pins']) == WEIGHTS and media['source']['sha256'] == SOURCE, 'media binding')
    return dict(schema='front-only-first-block-v1', worker=WORKER, host=HOST, adapter=ADAPTER,
                backend=SOURCE, checkpoint=WEIGHTS, inputs=inputs.RESULT, request_stream=STREAM,
                resets=8, seed=60500, shape=[16, 7], interface=INTERFACE.copy(),
                pairs={axis: [[i, i ^ bit] for i in range(8) if not i & bit]
                       for axis, bit in [('role', 4), ('text', 2), ('image', 1)]},
                cases=[dict(index=i, packet=r['packet'], request=pin([STREAM, i, r['packet']]))
                       for i, r in enumerate(prereq['rows'])])


def locked():
    plan = spec()
    require(canonical(load('action-plan.json')) == canonical(plan), 'unregistered response panel')
    return plan


def messages():
    """Generate the exact reset/predict requests with the original host whitelist. No worker."""
    import preprocess260 as prev
    plan = locked()
    packets = prev.host_packets()
    require([digest(v) for v in packets] == [v['packet'] for v in plan['cases']], 'host sees other packets')
    stream = tuple(x for pkt in packets for x in (RESET, pkt))
    require(digest(b''.join(stream)) == STREAM, 'changed wire')
    return stream


def unpack(reply):
    require(type(reply) is dict and set(reply) == {'chunk', 'ms'} and type(reply['ms']) is float
            and math.isfinite(reply['ms']) and reply['ms'] > 0, 'bad reply or measurement')
    block = reply['chunk']
    require(type(block) is list and len(block) == 16 and all(type(r) is list and len(r) == 7 for r in block),
            'not a complete response')
    flat = [v for row in block for v in row]
    require(all(type(x) is float and -1 <= x <= 1 and struct.unpack('<f', struct.pack('<f', x))[0] == x
                for x in flat), 'not the original finite float32 output')
    return struct.pack('<112f', *flat)


def select(blob, group):
    return b''.join(blob[start:start+4] for t in range(16) for i in GROUPS[group]
                    for start in (4*(7*t + i),))


def contrast(a, b):
    require(len(a) == len(b) == 448, 'one complete pair required')
    left, right = struct.unpack('<112f', a), struct.unpack('<112f', b)
    different = [i for i, (u, v) in enumerate(zip(left, right, strict=True)) if u != v]
    changed = [i for i in range(112) if a[4*i:4*i+4] != b[4*i:4*i+4]]
    return dict(byte_equal=not changed, numeric_equal=not different,
                signed_zero_changes=len(changed) - len(different),
                first_numeric=[different[0]//7 + 1, different[0]%7 + 1] if different else None,
                per_group={g: sum(i%7 in axes for i in different) for g, axes in GROUPS.items()})


def inspect(transmitted, stdout, *, elapsed_ns):
    """Read independently logged sent bytes and raw worker lines, not a post-hoc re-encoding."""
    plan = locked()
    require(type(transmitted) is bytes and digest(transmitted) == STREAM, 'missing or changed sent stream')
    require(type(stdout) is bytes and 0 < len(stdout) <= 1 << 20 and stdout.endswith(b'\n'), 'partial output')
    lines = stdout[:-1].split(b'\n')
    require(len(lines) == 17, 'wrong reply count')
    reply = [json.loads(line, object_pairs_hook=unique) for line in lines]
    require(canonical(reply[0]) == canonical(dict(interface=INTERFACE, file_sha256=ADAPTER)), 'wrong adapter')
    blocks, report = [], []
    for i, case in enumerate(plan['cases']):
        require(canonical(reply[2*i+1]) == b'{"reset":true}', 'missing or invalid reset')
        block = unpack(reply[2*i+2])
        blocks.append(block)
        report.append(dict(request=case['request'], ms=reply[2*i+2]['ms'], block=digest(block),
                           channels={k: digest(select(block, k)) for k in GROUPS}))
    require(type(elapsed_ns) is int and elapsed_ns > 0 and
            math.fsum(v['ms'] for v in report) <= elapsed_ns / 1e6, 'inconsistent process clock')
    axes = {k: [contrast(blocks[i], blocks[j]) for i, j in pairs] for k, pairs in plan['pairs'].items()}
    return dict(schema='front-only-response-audit-v1', plan=pin(plan), stdout=digest(stdout), elapsed_ns=elapsed_ns,
                responses=report, comparisons=axes, byte_matches={k: sum(v['byte_equal'] for v in pairs)
                for k, pairs in axes.items()}, role_invariant=all(v['byte_equal'] for v in axes['role']),
                hardware_verified=None, policy_episodes=0, score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--freeze', action='store_true')
    cli.add_argument('--check-host', action='store_true')
    args = cli.parse_args()
    if args.freeze:
        with (HERE / 'action-plan.json').open('xb') as f:
            f.write(canonical(spec()) + b'\n')
    print('Protocol:', pin(locked()), '| no worker, no score')
    if args.check_host:
        print('Host wire:', digest(b''.join(messages())))
