"""Fixed dev validation, memorization checks and the separate twenty-episode sentinel."""
from __future__ import annotations

from collections import Counter
import sys

from dev_home import LAYOUTS, PAIRS, SHARED, require
from dev_corpus import assignments
from factor_spec import ARMS, BUDGETS, SEEDS, prompt
from factor_train import control_ids

BASELINES = ('A0', 'A1')


def run_keys():
    return [(k, 0, 0) for k in BASELINES] + [(arm, seed, step) for seed in SEEDS for arm in ARMS
                                             for step in BUDGETS]


def val_keys():
    return [(t, i, layout, letter) for t in range(3) for i in range(40, 50)
            for layout in LAYOUTS for letter in 'AB']


def controls(condition):
    keys = assignments(condition)
    return [keys[j] for j, _ in control_ids(keys)]


def dev_keys(arm):
    require(arm in ARMS + BASELINES, 'Unknown policy')
    ctrl = sorted(set(controls('D0')) | set(controls('D1'))) if arm in BASELINES else controls(arm[2:])
    keys = val_keys() + ctrl
    require(len(set(keys)) == len(keys) == (138 if arm in BASELINES else 132), 'Evaluation count')
    return sorted(keys)


def instruction(key):
    t, i, layout, letter = key
    require(type(t) is int and type(i) is int and tuple(key) in dev_keys('A0'), 'Unregistered episode')
    return prompt(t if letter == 'A' else PAIRS[t])


def clean_sentinel():
    sys.path.insert(0, str(SHARED.parents[1] / 'scripts'))
    from vla_diag import selection, contract
    from smolvla_external import INTERFACE
    eps, nc = selection('core', contract(INTERFACE))
    rows = [e for e in eps if e['init_index'] == 4 and e['probe'] == 's0']
    require(not nc and len(rows) == len({e['task_uid'] for e in rows}) == 20 and
            Counter(r['suite'] for r in rows) == {s:5 for s in ('libero_spatial','libero_object','libero_goal','libero_10')}
            and all(e['suite'] != 'libero_object' or 0 <= e['suite_task_index'] < 7 for e in rows), 'Sentinel drift')
    return rows


def asset_id(lib):
    """One ordered digest over exactly the 20 sentinel BDDL/init pairs. Never scan a suite."""
    from hashlib import sha256
    out = sha256()
    for e in clean_sentinel():
        for folder, suffix in [('bddl_files','.bddl'), ('init_files','.pruned_init')]:
            path = lib/folder/e['suite']/(e['task_name']+suffix)
            data = path.read_bytes()
            if suffix == '.bddl':
                data = data.replace(b'\r\n', b'\n')
            out.update(sha256(data).digest())
    return out.hexdigest()

CLEAN_ASSET_ID = '38f3617c93fe95c812bca398d542252b1ff891d5690a2498db2d1eb3ba00c706'
