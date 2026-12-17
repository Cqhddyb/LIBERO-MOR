"""Final predeclared grid on the one case without a successful controller witness."""
import json
from pathlib import Path
import sys

from witness import oracle, trial


def run(root, out):
    g = json.loads((root / 'oracle-4-1-drop.json').read_bytes())
    task = g['task']
    ref = oracle.refs()[task, 1, 'original']
    prior = g['rows'][0]
    assert prior['cell'] == 'original_A' and prior['reference'] == 'no_grasp'
    row = oracle.load_groups()[task, 1]['original_A']
    states, _ = oracle.read_source(task, row)
    env = oracle.make_env(task)
    rows = []
    try:
        grid = [(y, z) for y in (-20, -10, 10, 20) for z in (0, -6)] + [(0, -10), (0, -14)]
        for lateral, mm in grid:
            item = trial(env, row, states[1], ref, prior, mm, lateral)
            print(lateral, mm, item['status'], flush=True)
            rows.append(dict(lateral_mm=lateral, **item))
    finally:
        env.close()
    out.write_bytes((json.dumps(rows, separators=(',', ':'), allow_nan=False)+'\n').encode())


if __name__ == '__main__':
    run(Path(sys.argv[1]), Path(sys.argv[2]))
