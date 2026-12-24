"""Verify private traces locally on the runner. Export no raw inputs, actions, or distractor names."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from audit_dev import summarize
from supervisor import BLOCK, CORE, TICKS, require, select_dev


def sha(x):
    return hashlib.sha256(x).hexdigest()


GRAY = sha(bytes([128]) * (2 * 256 * 256 * 3))


def check_input(call, masked):
    require((call['rgb_sha256'] == GRAY) == masked, 'Incorrect gray intervention')
    require(0 < call['infer_ms'] < math.inf, 'Latency')
    if call['tool'] != 'REJECT':
        require(call['response_sha256'] == sha(call['tool'].encode()), 'Response commitment')


def check_row(row, path):
    require(json.loads((path / 'result.json').read_bytes()) == row, 'Row changed')
    calls_raw = (path / 'decisions.json').read_bytes()
    require(sha(calls_raw) == row['calls_sha256'], 'Decision log changed')
    calls = json.loads(calls_raw)
    require([c['tool'] for c in calls] == row['tools'] and
            [c['shadow']['tool'] for c in calls if 'shadow' in c] == row['shadow'], 'Commands')
    with np.load(path / 'actions.npz', allow_pickle=False) as z:
        raw, executed = z['raw'], z['executed']
    for x, k in ((raw, 'requested_sha256'), (executed, 'actions_sha256')):
        require(x.dtype == np.float32 and x.shape == (TICKS, 7) and np.isfinite(x).all()
                and np.abs(x).max() <= 1 and sha(x.tobytes()) == row[k], 'Action trace')
    expected = raw.copy()
    pe = row['probe_events']
    if pe.get('c3b_triggered'):
        start = pe['c3b_trigger_step']  # 1-based completed step; next one has this zero-based index.
        expected[start:start+15, 6] = -1.
    require(np.array_equal(expected, executed) and (executed[:, 6] < 0).sum() == row['open_ticks']
            and (executed[:, 6] > 0).sum() == row['close_ticks'], 'Execution or grip mismatch')
    for i, c in enumerate(calls):
        start, cmd = i * BLOCK, c['tool']
        require(c['start'] == start and c['ticks'] == (TICKS-start if cmd == 'STOP' else BLOCK), 'Tool clock')
        if row['arm'] != 'expert':
            check_input(c, row['arm'] == 'gray')
        if row['arm'] == 'live':
            check_input(c['shadow'], True)
            require(c['input_sha256'] != c['shadow']['input_sha256'], 'No gray intervention')
        x = raw[start:start+c['ticks']]
        if cmd in ('STOP', 'REJECT', 'RELEASE'):
            g = 1 if start and raw[start-1, -1] > 0 and cmd != 'RELEASE' else -1
            require((x[:, :6] == 0).all() and (x[:, 6] == g).all(), 'Brake/release')
        if cmd == 'BACKOFF':
            require((x[:, 6] == -1).all(), 'Backoff grip')
    return calls


def project(doc):
    public = deepcopy(doc)
    eps = select_dev(json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes()))
    targets = {e['primary_targets'][0] for e in eps}
    for row in public['rows']:
        pe = row['probe_events']
        if pe['first_grasp_instance'] is not None and pe['first_grasp_instance'] not in targets:
            pe['first_grasp_instance'] = 'other'
        # Only identity-level fields are elided. The original 021 contact scores remain unchanged.
        for k in ('terminal_contact_steps', 'terminal_disallowed'):
            row['score'].pop(k, None)
    public['summary'] = summarize(public)
    for arm, summary in public['summary'].items():
        original = deepcopy(doc['summary'][arm])
        inst = original['slip']['first_grasp_instance']
        if inst is not None and inst not in targets:
            original['slip']['first_grasp_instance'] = 'other'
        require(summary == original, 'Projection changed outcomes')
    return public


def export(root):
    doc = json.loads((root / 'development.json').read_bytes())
    require(summarize(doc) == doc['summary'], 'Private summary drift')
    logs = {(r['arm'], r['probe']): check_row(r, root / r['probe'] / r['arm']) for r in doc['rows']}
    for arm, p in logs:
        if arm != 'live':
            continue
        # The independent gray rollout shares its prefix with the shadow up to the first disagreement.
        for live, gray in zip(logs['live', p], logs['gray', p]):
            require(gray['input_sha256'] == live['shadow']['input_sha256'], 'Different prefix under same history')
            require(gray['response_sha256'] == live['shadow']['response_sha256'], 'Nondeterministic gray call')
            if live['tool'] != gray['tool']:
                break
    return project(doc)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    result = export(args.root)
    with args.output.open('x', encoding='utf8') as f:
        json.dump(result, f, sort_keys=True, allow_nan=False, indent=2)
        f.write('\n')
    print('Verified 18 private rows. Public digest:', sha(args.output.read_bytes()))
