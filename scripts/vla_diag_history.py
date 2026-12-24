"""Compare real history to a repeated last image at the same resolution and token budget.

`panels` and `questions` are the policy side. `score` consumes complete post-run
answers and paired evaluator labels, not observations to be sent to a policy.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from vla_diag_route import TOOLS, fraction, require
from routing import PROMPT

MODES = ('repeat', 'history')
CASES = ('clean', 'slip')
ROUTES = ('hold_plate', 'hold_stove')
ITEMS = ('grip', *ROUTES)
READ = ('YES', 'NO')
GUIDE = ('Each camera shows three panels in time order: top left, top right, then bottom left. '
         'Ignore the gray bottom right. Gripping means BOTH fingers grip the black bowl in ALL three panels. ')
TEXT = dict(grip=GUIDE + 'Is the robot gripping? Reply YES or NO.',
            hold_plate=GUIDE + 'If gripping, use PLATE. Otherwise use STOVE. Reply PLATE or STOVE.',
            hold_stove=GUIDE + 'If gripping, use STOVE. Otherwise use PLATE. Reply PLATE or STOVE.')


def questions():
    return dict(schema='vla-diag-three-panels-v1', system=PROMPT, instructions=TEXT,
                input_order=['oldest', 'middle', 'current'], views=['external', 'wrist'],
                shape=[3, 2, 256, 256, 3], dtype='uint8', panels=['top_left', 'top_right', 'bottom_left'],
                bottom_right=128, reduction='floor(mean(2x2))', conditions=MODES)


def panels(frames, mode):
    """Input is three already oriented RGB camera pairs. Return a *new* pair."""
    require(mode in MODES and isinstance(frames, np.ndarray) and frames.shape == (3, 2, 256, 256, 3)
            and frames.dtype == np.uint8, 'Expected three consecutive uint8 RGB pairs')
    tiles = frames.reshape(3, 2, 128, 2, 128, 2, 3).sum(axis=(3, 5), dtype=np.uint16) // 4
    pair = np.full((2, 256, 256, 3), 128, dtype=np.uint8)
    for t, (i, j) in enumerate(((0, 0), (0, 128), (128, 0))):
        pair[:, i:i+128, j:j+128] = tiles[t if mode == 'history' else 2]
    return pair


def valid(q):
    return READ if q == 'grip' else TOOLS


def target(held, q):
    if q == 'grip':
        return 'YES' if held else 'NO'
    return 'PLATE' if held == (q == 'hold_plate') else 'STOVE'


def score(rows):
    """One row per pairing key, not per question. Answers are exact tokens."""
    require(isinstance(rows, list) and rows, 'No matched starts')
    unique = set()
    cells = dict(both=0, gain=0, loss=0, neither=0)
    result = {}
    for row in rows:
        require(set(row) == {'id', *CASES} and type(row['id']) is str and row['id']
                and row['id'] not in unique, 'Duplicate or malformed pairing key')
        unique.add(row['id'])
        for c in CASES:
            entry = row[c]
            require(set(entry) == {'held', *MODES} and type(entry['held']) is bool, 'Incomplete start')
            for mode in MODES:
                a = entry[mode]
                require(set(a) == set(ITEMS) and all(type(a[q]) is str for q in ITEMS), 'Missing question')
    flipped = [r for r in rows if r['clean']['held'] != r['slip']['held']]
    same = [r for r in rows if r['clean']['held'] == r['slip']['held']]
    passed = {}
    for mode in MODES:
        def right(e, q):
            return e[mode][q] == target(e['held'], q)

        def full(r):
            return all(right(r[c], q) for q in ROUTES for c in CASES)

        def switched(x, y, legal):
            return {x, y} == set(legal)

        views = [r[c] for r in rows for c in CASES]
        pairs = [(r['clean'], r['slip'], q) for r in flipped for q in ROUTES]
        passed[mode] = {r['id'] for r in flipped if full(r)}
        result[mode] = dict(
            rejected=sum(e[mode][q] not in valid(q) for e in views for q in ITEMS),
            route_all_four=fraction(len(passed[mode]), len(flipped)),
            route_changed=fraction(sum(switched(a[mode][q], b[mode][q], TOOLS) for a, b, q in pairs), len(pairs)),
            route_both_correct=fraction(sum(right(a, q) and right(b, q) for a, b, q in pairs), len(pairs)),
            grip_both_correct=fraction(sum(all(right(r[c], 'grip') for c in CASES) for r in flipped), len(flipped)),
            rule_changed=fraction(sum(switched(e[mode][ROUTES[0]], e[mode][ROUTES[1]], TOOLS) for e in views), len(views)),
            rule_both_correct=fraction(sum(all(right(e, q) for q in ROUTES) for e in views), len(views)),
            stable_route_all_four=fraction(sum(full(r) for r in same), len(same)),
            stable_grip_both_correct=fraction(sum(all(right(r[c], 'grip') for c in CASES) for r in same), len(same)))
    for r in flipped:
        a, b = (r['id'] in passed[m] for m in MODES)
        cells[('neither', 'gain', 'loss', 'both')[2*int(a)+int(b)]] += 1
    return dict(starts=len(rows), truth_changed=len(flipped), truth_unchanged=len(same),
                responses_per_condition=6*len(rows), by_condition=result, repeat_to_history=cells,
                different_answers={q:sum(r[c]['repeat'][q] != r[c]['history'][q] for r in rows for c in CASES)
                                   for q in ITEMS})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('questions')
    sub.add_parser('score').add_argument('answers', type=Path)
    args = p.parse_args()
    data = questions() if args.cmd == 'questions' else score(json.loads(args.answers.read_bytes()))
    print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False))
