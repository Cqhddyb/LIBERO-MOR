"""Rebuild the DB-CogACT entry preview. No device, execution, scoring or reservation."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'codex-257-atlas-policy-entry'
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(BASE)]
import audit257 as old
import vla_diag_atlas_entry as entry
from vla_diag_atlas_receipts import pin, load, require, trial_key

ADAPTER = '1b88be22c956364185cf6e014a598f55ed0b7af9c7fe86d2f36f6819b265f4fc'
WEIGHTS = '0f028af0d1e4c9490ebf74d5ad48277618806d613e8f896817c8342a65a4f6b5'
IDENTITY = dict(policy=WEIGHTS, adapter=ADAPTER, reset_seed=60500)
PARENT = '48162d6b2ab8395985c1704ead661b14fd1ab8be915a4aac7592aab834b3b639'


def preview(pilot, full, prior, references, media):
    old.subset(pilot, full)
    require(pin(prior) == PARENT and prior['models']['cogact']['decision'] == 'candidate', 'review changed')
    require(pin(media['pins']) == WEIGHTS and len(media['pins']) == 13 and len(media['tensors']) == 4
            and sum(media['tensors'].values()) == 844 and media['config']['chunk_size'] == 16
            and media['source']['files'] == 82 and media['source']['sha256'] ==
            '7d80b88ec257cf505f7544d2881c7f877f8d512c0d4a6cf41b944aebf467082e'
            and media['config']['action_dim'] == 7 and media['config']['model_type'] == 'dexbotic_cogact', 'media')
    reserved = set()
    for model, label in old.EXISTING.items():
        keys = entry.index_keys(full, references[label]['identity'])
        require(pin(keys) == prior['models'][model]['referenced']['keys'], 'reference mismatch')
        reserved.update(keys.values())
    other = entry.index_keys(full, prior['smol']['identity'])
    require(pin(other) == prior['smol']['full_keys'], 'third policy mismatch')
    reserved.update(other.values())  # reserve all, including scheduled requests without receipts
    require(len(reserved) == 1230, 'old policies collided')
    keys = entry.preview(full, IDENTITY, reserved)['keys']
    jobs = []
    for i, (rid, row) in enumerate(full.items()):
        t = row['task']
        require(trial_key(t, IDENTITY) == keys[rid], 'independent identity')
        if rid in pilot:
            jobs.append(dict(index=i, request=rid, key=keys[rid]))
    require(len(jobs) == 12 and all(job['request'] == k for job,k in zip(jobs, pilot, strict=True)), 'pilot')
    return dict(schema='atlas-front-skill-entry-v1', parent=PARENT, pilot=entry.PILOT, full=entry.FULL,
                identity=IDENTITY, media=pin(media), jobs=jobs, full_keys=pin(keys), reserved_other_keys=len(reserved),
                host_views=['agentview', 'robot0_eye_in_hand'], policy_views=['agentview'], uses_language=True,
                uses_proprio=False, horizon=16, calls_per_full_episode=35, authorized=False, score=None,
                policy_episodes=0, complete=False)


def report():
    old.pinned(HERE/'cogact_external.py', ADAPTER)
    return preview(entry.inventory('pilot'), entry.inventory('full'), load((BASE/'entry.json').read_bytes()),
                   entry.native.source()['profiles'], load((HERE/'media.json').read_bytes()))


if __name__ == '__main__':
    require(sys.argv[1:] in ([], ['--freeze']), 'invalid option')
    r = report()
    target = HERE/'entry.json'
    if sys.argv[1:]:
        target.open('xb').write(json.dumps(r, sort_keys=True, indent=2).encode() + b'\n')
    require(pin(load(target.read_bytes())) == pin(r), 'preview changed')
    print(pin(r), r['full_keys'], 'not authorized, no model result')
