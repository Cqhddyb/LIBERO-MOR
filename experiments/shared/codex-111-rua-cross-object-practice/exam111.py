"""Fresh worker for each release and declaration, with practice selected only by the host."""
import argparse
import json
from pathlib import Path

import freeze111 as frozen
import peer111 as physics
import exam107 as host


def run(out, model_cmd, sim_cmd, stop):
    frozen.need(stop in (8, 96), 'unregistered count')
    host.run(out, model_cmd, sim_cmd, stop, physics=physics, frozen=frozen, pilot=8)


def validate(index, item, parent):
    return host.validate(index, item, parent, physics=physics, frozen=frozen)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out', type=Path)
    ap.add_argument('--stop', type=int, choices=(8, 96), default=8)
    ap.add_argument('--model', required=True, help='trusted inference argv as JSON')
    ap.add_argument('--physics', required=True, help='trusted physics argv as JSON')
    args = ap.parse_args()
    run(args.out, json.loads(args.model), json.loads(args.physics), args.stop)
