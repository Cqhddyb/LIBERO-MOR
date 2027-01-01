"""Verify the proposed FAST roster using public request records only, never a grant."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts'), str(SHARED/'codex-459-atlas-oft-native-pairs')]
import panel459 as old
from panel459 import entry, verified, load, require, pin, trial_key, source

OFT = '12e5933f926ab06344c78a0660b07c20eff48c7ddb843e7f9d6625cb82210f22'
FAST = 'f2168490fe46ec4084a81d300613458f375c5ac7aefa62d1295f5ab935fb6968'
ADAPTER = '21a17ceaa2b36f10feea1152e1c480a995913fe81e8f4b1d92cda23064bfb81a'


def records(root, key):
    raw = (root/'index.json').read_bytes()
    require(entry.gate.digest(raw) == key, 'different index')
    index = load(raw)
    require(index['hz'] == 20 and index['budget'] == 560 and index['reset_ticks'] == 30, 'wrong clock')
    rows = {}
    for slot, item in enumerate(index['entries']):
        require(item['path'] == f'{slot:04}', 'ordered metadata only')
        path = root/item['path']/'request.json'
        require(not path.is_symlink() and not path.parent.is_symlink(), 'untrusted kit')
        raw = path.read_bytes()
        require(entry.gate.digest(raw) == item['record'], 'record mismatch')
        row = load(raw)
        rid = row['task']['request_id']
        require(rid == item['request'] and rid not in rows, 'duplicate request')
        rows[rid] = row
    return rows


def preview(pilot_dir, full_dir, additional_claims):
    # The source digest in the existing index covers bytes, including the final newline.
    from vla_diag_atlas_receipts import digest
    require(digest(FAST) and digest(ADAPTER), 'media incomplete')
    require(source(old.SCRIPTS/'vla_diag_pi0_fast_chunk.py') == ADAPTER, 'different adapter')
    proof = verified(HERE/'checkpoint.json', FAST)
    require(len(proof) == 14 and sum(x['size'] for x in proof) == 10849709967, 'incomplete manifest')
    prior = verified(old.HERE/'plan.json', OFT)
    prior_pair = verified(old.HERE/'pair.json', 'de14f4c7e2f9230a0f5a5c5ed2d9ee1ef65207224911a6a4900295857dbda03a')
    require(prior_pair['plan'] == OFT and prior_pair['claims'] == 148 and
            [r['receipt']['ticket'] for r in prior_pair['rows']] == prior['jobs'][:2], 'different OFT pair')
    pilot, full = records(pilot_dir, entry.PILOT), records(full_dir, entry.FULL)
    require([pin(r) for r in full.values()] == prior['records'] and
            [list(full)[k] for k in old.SLOTS] == list(pilot) and
            all(pin(row) == pin(full[k]) for k,row in pilot.items()), 'changed pilot or full panel')
    used = old.previous_keys(full, pilot, prior['previous_profiles'])
    require(pin(sorted(used)) == prior['protected_native_keys'], 'previous identities')
    oft = entry.index_keys(full, prior['actor'])
    require([(k, v) for k, v in oft.items()] == [(j['request'], j['key']) for j in prior['jobs']], 'OFT drift')
    used.update(oft.values())
    require(len(used) == 6*410, 'not six distinct rosters')
    protected = used | set(prior['blocked_other_keys'])
    protected.update(pin([op, k]) for op in ('reset','replay','world-reset') for k in used)
    require(type(additional_claims) is list and all(digest(k) for k in additional_claims), 'claim format')
    protected.update(additional_claims)
    actor = dict(policy=FAST, adapter=ADAPTER, reset_seed=60500)
    jobs = entry.preview(full, actor, protected)['keys']
    candidates = [*jobs.values(), *(pin([op, k]) for op in ('reset','replay','world-reset') for k in jobs.values())]
    old.unique(candidates, protected)
    require(all(jobs[k] == trial_key(t['task'], actor) for k,t in full.items()), 'inconsistent keys')
    subset = entry.index_keys(pilot, actor)
    require(subset == {k: jobs[k] for k in pilot}, 'kit-dependent keys')
    return dict(schema='atlas-fast-preflight-1', identity=actor, prior=OFT, other_native_keys=len(used),
                pilot=entry.PILOT, full=entry.FULL, jobs=len(jobs), full_keys=pin(jobs),
                pilot_slots=list(old.SLOTS), pilot_keys=pin(subset), horizon=10, ticks=560, hz=20,
                calls_per_episode=56, policy_episodes=0, authorized=False, gate_passed=False, score=None)


if __name__ == '__main__':
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pilot', type=Path)
    parser.add_argument('full', type=Path)
    parser.add_argument('--claims', type=Path, help='Additional spent and uncertain keys; never an authorization')
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    result = preview(args.pilot, args.full, load(args.claims.read_bytes()) if args.claims else [])
    path = HERE/'entry.json'
    if args.save:
        with path.open('xb') as f:
            f.write((json.dumps(result, sort_keys=True, indent=2) + '\n').encode())
    require(load(path.read_bytes()) == result, 'different preview')
    print(pin(result), result['jobs'], result['other_native_keys'], 'no dispatch')
