"""Only synthetic inputs and invented actions. This demo never loads a weight or simulator."""
from pathlib import Path
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def demonstration_worker(role):
    # An isolated implementation of the fixture, with no imports from the evaluator.
    from open_worker333 import serve
    def predict(obs):
        front, wrist, _ = obs.arrays()
        block = np.zeros((10,7), dtype=np.float32)
        block[:, 6] = -1.
        if role == 'upper':
            block[3:, 0] = .125 if wrist[0,0,0] else .25
            return bool(front[0,0,0]), block
        block[3:, 0] = -.125
        return block
    serve(role, predict)


def example_argv(role):
    return [sys.executable, '-B', '-I', str(Path(__file__).resolve()), role]


def decisions(arm):
    # Normalize time only. Retain the packet, proposed and applied actions and hand-back grants.
    return dict(arm=arm['arm'], grants=arm['grants'],
                rows=[{k:v for k,v in q.items() if k != 'ns'} for q in arm['rows']])


def exercise():
    import example333 as example
    import open_pipes333 as pipes
    from open_pipes333 import oc, require
    with tempfile.TemporaryDirectory() as tmp:
        oracle = example.example(tmp)
    reg = oc.plan(0, oc.pin('pipe-example-start'), example.TEXT, oc.pin('pipe-upper'), oc.pin('pipe-skill'))
    doc = dict(registration=reg, arms=[])
    with tempfile.TemporaryDirectory() as tmp:
        for arm, expected in zip(oc.order(0), oracle['arms'], strict=True):
            world = example.Display()
            tape, row = pipes.execute(tmp, reg, arm, example.TEXT, world.observe(), world.step,
                                      example_argv('upper'), example_argv('skill'))
            require(decisions(row) == decisions(expected) and world.pictures == 28 and world.ticks == 280 and
                    oc._fingerprints(tape) == [v for q in expected['rows'] for v in q['applied']], 'IPC drift')
            doc['arms'].append(row)
    card = oc.verify(doc, oc.pin(reg), oc.pin(doc))
    return dict(synthetic=True, score=None, paired_queries=sum(v['upper_calls'] for v in card['arms'].values()),
                proposals=sum(v['upper_calls']+v['skill_calls'] for v in card['arms'].values()),
                acknowledged_ticks=sum(row['ticks'] for row in doc['arms']),
                handbacks={role:r['returned'] for role,r in card['arms'].items()},
                contrast=card['comparisons']['hybrid__takeover'],
                output_commitment=oc.pin([decisions(row) for row in doc['arms']]))


if __name__ == '__main__':
    if sys.argv[1:] in (['upper'], ['skill']):
        demonstration_worker(sys.argv[1])
    elif sys.argv[1:] == ['exercise']:
        import json
        print(json.dumps(exercise(), sort_keys=True))
    else:
        raise SystemExit('usage: python -B -I exercise333.py exercise')
