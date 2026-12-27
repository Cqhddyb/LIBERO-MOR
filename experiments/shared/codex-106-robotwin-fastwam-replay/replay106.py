"""Play 052's qpos stream through pinned RoboTwin CPU physics and stop at the first mismatch."""
from __future__ import annotations

import argparse
from pathlib import Path

from archive106 import FIELDS, THRESHOLDS, encode, geometry, need, recover, sha, source
from cpu106 import FILES, VERSIONS, build, snapshot

SETUP = '4c2fe5583367f2161b430660a2a482e05dea6bee20832467f8facd613e215473'
SOURCE = '202713e4b706d752502a67b920442561a97af8285e5c4cc4dff03c7a35f5dc88'


class Divergence(Exception):
    pass


def replay(task, actions, expected, observe, convert):
    """Observe immediately after each real step. Only live native success can stop the robot."""
    actual = []
    first = dict.fromkeys(THRESHOLDS)
    held = dict.fromkeys(THRESHOLDS, 0)
    native = task.check_success
    completed = 0
    index = 0
    holding = False
    mismatch = None

    def reject(kind, **data):
        raise Divergence(dict(reason=kind, action=index, matched=len(actual), **data))

    def check():
        frame = observe(task)
        t = len(actual) + 1
        if t > len(expected):
            reject('extra frame', frame=t)
        ref = expected[t-1]
        if encode(frame) != encode(ref):
            fields = [k for k in FIELDS if encode(frame[k]) != encode(ref[k])]
            reject('geometry', frame=t, fields=fields, observed=frame, reference=ref)
        _, flags = geometry(frame)
        stop = bool(native())
        if stop != flags['strict']:
            reject('native predicate', frame=t, native=stop, strict=flags['strict'])
        for k, passed in flags.items():
            if passed and first[k] is None:
                first[k] = t
            if holding:
                held[k] += int(passed)
        actual.append(frame)
        return stop

    task.check_success = check
    try:
        for index, a in enumerate(actions, 1):
            holding = a['source'] == 'terminal_hold'
            if len(actual)+1 != a['first'] or bool(task.eval_success) != holding:
                reject('command start')
            if holding:
                task.eval_success = False  # 052 reissues the final qpos; no physical state reset
            task.take_action(convert(a['command']), action_type='qpos')
            if task.take_action_cnt != index or len(actual) != a['last']:
                reject('command boundary', expected_end=a['last'], calls=int(task.take_action_cnt))
            if bool(task.eval_success) != geometry(actual[-1])[1]['strict']:
                reject('termination flag')
            completed += 1
        if len(actual) != len(expected) or not task.eval_success:
            reject('incomplete')
    except Divergence as exc:
        mismatch = exc.args[0]
    finally:
        task.check_success = native
    return dict(mismatch=mismatch, projection_match=mismatch is None, completed_calls=completed,
                matched_checks=len(actual), matched_prefix_sha256=sha(encode(actual)),
                first_geometry_pass=first, hold_counts=held)


def main(root):
    output = Path.cwd() / 'receipt.json'
    root = root.resolve(strict=True)
    need(not output.exists() and not output.is_relative_to(root), 'need fresh output outside simulator')
    actions, expected, _ = recover(source(root/'traces/codex-052/lift_pot_seed0_expertcheck2.json'))
    need(sha(encode(FILES)) == SOURCE, 'source set changed')
    task = build(root)
    import numpy as np
    import torch
    need(int(task.model_id) == 0 and sha(encode(snapshot(task))) == SETUP, 'nominal setup drift')
    result = replay(task, actions, expected, snapshot, lambda x: np.asarray(x, dtype=np.float32))
    need(not torch.cuda.is_initialized(), 'unexpected CUDA')
    result.update(protocol='codex-106-cpu-projection-v1', seed_attempted=100000, model_id=0,
                  effective_seed_stored=False, setup=SETUP, versions=VERSIONS, source=SOURCE,
                  actions_sha256=sha(encode(actions)), cuda=False, renderer=False,
                  new_policy_calls=0, admitted_trials=0)
    with output.open('xb') as out:
        out.write(encode(result)+b'\n')
    print('CPU-REPLAY', encode(result).decode())
    return 0 if result['projection_match'] else 2


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root', type=Path)
    raise SystemExit(main(ap.parse_args().root))
