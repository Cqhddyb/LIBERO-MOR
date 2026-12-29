"""Rebuild the 12 issued SmolVLA keys and check physical, camera and timing evidence offline."""
import json
from math import fsum
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
from vla_diag_atlas_receipts import check, kit_records, load, pin, require, trial_key

KIT = '4d9f7b34aef4aaa3ca81898fe29245f6f4458b402f61a39b50e492aa7424c672'
ENTRY = '48162d6b2ab8395985c1704ead661b14fd1ab8be915a4aac7592aab834b3b639'
PAIR = '868a5a5ef39d3e9d9a3d9afb330bde11fce670291a56898f845a036fc89e5bf9'
SUFFIX = 'bdb60447d13703e4822a694097e8aa11abdcae7a52ba66d2856ded7088288ddf'
LEDGER = '45f1b453d5b0a680e2fa00dd78471ebee787521e7cecaa9e774ac80c6cb86ddd'


def read(name, digest):
    p = HERE/name
    require(not p.is_symlink() and p.is_file(), 'missing evidence')
    doc = load(p.read_bytes())
    require(pin(doc) == digest, 'different ' + name)
    return doc


def receipts():
    pair, rest = read('pair-b.json', PAIR), read('suffix-b.json', SUFFIX)
    require(len(pair) == 2 and len(rest) == 10 and pin(pair+rest) == LEDGER, 'wrong release boundary')
    return pair+rest


def verify(records, rows):
    entry = read('entry.json', ENTRY)
    model = entry['smol']
    require(entry['pilot'] == KIT and model['horizon'] == 10 and model['identity']['reset_seed'] == 60500
            and len(records) == len(rows) == len(model['jobs']) == 12, 'incomplete pilot')
    clocks, keys, starts, arenas = [], set(), set(), set()
    before = None
    for i, ((rid, row), receipt, job) in enumerate(zip(records.items(), rows, model['jobs'], strict=True)):
        t = row['task']
        key = trial_key(t, model['identity'])
        require(key not in keys and job == dict(key=key, request=rid) and rid == t['request_id']
                and t['goal'] == ('ap-br', 'ar-bp')[i%2], 'unregistered or repeated trial')
        keys.add(key)
        if not i%2:
            require(t['start_id'] not in starts and t['arena'] not in arenas, 'aliased start')
            starts.add(t['start_id'])
            arenas.add(t['arena'])
            before = row
        else:
            require(before['task']['start_id'] == t['start_id'] and before['task']['arena'] == t['arena']
                    and before['expected']['bddl'] != row['expected']['bddl']
                    and all(before['expected'][k] == row['expected'][k] for k in ('trace','end','rgb','seed')),
                    'unmatched initial conditions')
        ticket = dict(slot=i, request=rid, key=key, kit=KIT)
        clocks.append(check(row, receipt, ticket, model['horizon']))
    totals = {k:round(fsum(c[k] for c in clocks), 6) for k in ('sim_s', 'wall_s', 'blocked_s', 'wall_minus_sim_s')}
    return dict(ledger=pin(rows), starts=len(starts), workspaces=len(arenas), requests=len(keys),
                replayed_ticks=sum(c['ticks'] for c in clocks), policy_calls=sum(c['complete_calls'] for c in clocks),
                first_packets=len(clocks), total_seconds=totals,
                negative_gaps_with_wait=sum(c['wall_minus_sim_s'] < 0 and c['blocked_s'] > 0 for c in clocks),
                score=None, full_panel=False, new_episodes=0)


def audit(root):
    return verify(kit_records(root, KIT), receipts())


if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1])), sort_keys=True, indent=2))
