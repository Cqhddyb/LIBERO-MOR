"""Two checked renderings of one past control receipt; no practice provided."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import freeze114 as frozen
import peer114 as physics
import exam107 as host


def validate(index, item, original):
    row = host.validate(index, item, original, physics=physics, frozen=frozen)
    frozen.need(frozen.control_receipt(row['online']['receipts']) == physics.JOBS[index]['segment'],
                'receipt is not from this control segment')
    return row


def run(out, model_cmd, sim_cmd, stop):
    frozen.need(stop in (4, 64), 'unknown panel')
    host.run(out, model_cmd, sim_cmd, stop, physics=physics, frozen=frozen, pilot=4)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('--stop', type=int, choices=(4,64), required=True)
    p.add_argument('--model', required=True, help='trusted argv JSON')
    p.add_argument('--physics', required=True, help='trusted argv JSON')
    args = p.parse_args()
    run(args.out, json.loads(args.model), json.loads(args.physics), args.stop)
