"""Offline paired feedback controls for an external host. Standard library; no simulator access."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if not (HERE / 'vla_diag_rua_feedback.py').is_file():
    sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
else:
    sys.path.insert(0, str(HERE))
from vla_diag_rua_feedback import paired


def unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError('duplicate fields or measurements')
    return row


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def freeze(roster):
    if (type(roster) is not list or not roster or any(type(i) is not str or not i or i != i.strip() for i in roster)
            or len(roster) != len(set(roster))):
        raise ValueError('expected a nonempty ordered list of distinct request IDs')
    return hashlib.sha256(json.dumps(['rua-feedback-v1', roster], separators=(',', ':')).encode()).hexdigest()


def compare(roster, pin, rows):
    if pin != freeze(roster):
        raise ValueError('mismatched request inventory')
    return dict(roster=pin, order=['reference', 'frozen', 'feedback'], **paired(roster, rows))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    cmd = ap.add_subparsers(dest='op', required=True)
    cmd.add_parser('freeze').add_argument('roster', type=Path)
    score = cmd.add_parser('compare')
    score.add_argument('roster', type=Path)
    score.add_argument('outcomes', type=Path)
    score.add_argument('--pin', required=True)
    args = ap.parse_args()
    try:
        roster = load(args.roster)
        if args.op == 'freeze':
            print(freeze(roster))
        else:
            print(json.dumps(compare(roster, args.pin, load(args.outcomes)), sort_keys=True, indent=2))
    except (OSError, ValueError) as e:
        ap.error(str(e))


if __name__ == '__main__':
    main()
