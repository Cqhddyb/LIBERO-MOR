"""Exact complement of two measured grants in the locked 410-request kit. No dispatch."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-257-atlas-policy-entry'
sys.path.insert(0, str(PREV))
import independent257 as prior
from vla_diag_atlas_receipts import check, kit_records, load, pin, require, trial_key

FULL = 'a214d9c5ae1ff10519a9673b3e01998e5c733e87719a884a09604b8823936b35'
WORKER = 'b3a352e7a52e792beb1e0cbc5928601aadf0f3c09f96f06117483c16b64d3846'
PARTS = range(20)


def assemble(pilot, full):
    entry = prior.read('entry.json', prior.ENTRY)
    model = entry['smol']
    receipts = prior.receipts()
    require(prior.verify(pilot, receipts)['ledger'] == prior.LEDGER and len(full) == 410 and entry['full'] == FULL,
            'different inputs')
    used = {row['ticket']['request']:row['ticket'] for row in receipts}
    require(list(used) == [rid for rid in full if rid in pilot] and all(pin(full[r]) == pin(v) for r,v in pilot.items()),
            'pilot is not the measured subset')
    keys = {rid:trial_key(d['task'], model['identity']) for rid,d in full.items()}
    require(pin(keys) == model['full_keys'] and len(set(keys.values())) == 410, 'trial keys drifted')
    jobs, old, starts = [], [], set()
    for i, (rid, rec) in enumerate(full.items()):
        t = rec['task']
        require(t['request_id'] == rid and t['goal'] == ('ap-br','ar-bp')[i%2], 'wrong task or pair order')
        if not i%2:
            require(t['start_id'] not in starts, 'duplicate physical start')
            starts.add(t['start_id'])
            first = rec
        else:
            a = first['task']
            require(a['start_id'] == t['start_id'] and (rid in used) == (a['request_id'] in used)
                    and a['bddl_sha256'] != t['bddl_sha256'] and all(first['expected'][k] == rec['expected'][k]
                    for k in ('seed','trace','end','rgb')), 'pair split or shifted')
        if rid in used:
            ticket = used[rid]
            require(ticket['key'] == keys[rid], 'wrong previous assignment')
            old.append(dict(index=i, ticket=ticket))
        else:
            jobs.append(dict(slot=i, request=rid, key=keys[rid], kit=FULL))
    require(len(old) == 12 and len(jobs) == 398 and len(starts) == 205, 'wrong allocation')
    return dict(schema='atlas-native-complement-v1', kit=FULL, entry=prior.ENTRY,
                worker=WORKER, previous=prior.LEDGER, identity=model['identity'],
                horizon=10, ticks=560, hz=20, protected=old, blocks=[jobs[i:i+20] for i in range(0,len(jobs),20)])


def build(pilot, full):
    return assemble(kit_records(pilot,prior.KIT), kit_records(full,FULL))


def block(plan, part):
    require(type(part) is int and part in PARTS and len(plan['blocks']) == 20, 'invalid shard')
    slots = plan['blocks'][part]
    used = {v['ticket']['key'] for v in plan['protected']}
    all_jobs = [j for tasks in plan['blocks'] for j in tasks]
    all_keys = {j['key'] for j in all_jobs}
    require(len(slots) == (18 if part == 19 else 20) and len(all_keys) == len(all_jobs) == 398
            and len(used) == 12 and not used & all_keys and all(a['slot']%2 == 0 and b['slot'] == a['slot']+1
            for a,b in zip(slots[::2],slots[1::2],strict=True)), 'overlap or incomplete pair')
    return dict(plan=pin(plan), part=part, wave=part//5, tickets=slots)


def available(plan, part, claimed):
    """A request key is spent as soon as its launch is reserved, even if no motion follows."""
    job = block(plan, part)
    require(type(claimed) is list and len(set(claimed)) == len(claimed)
            and {r['ticket']['key'] for r in plan['protected']} <= set(claimed), 'incomplete claims')
    require(not {t['key'] for t in job['tickets']} & set(claimed), 'prior or unresolved attempt')
    return job


def recount(full, plan, part, rows):
    tasks = block(plan,part)['tickets']
    require(type(rows) is list and len(tasks) == len(rows), 'incomplete group')
    for t,r in zip(tasks, rows, strict=True):
        check(full[t['request']], r, t, plan['horizon'])
    n = len(rows)
    return dict(part=part, requests=n, starts=n//2, ledger=pin(rows), policy_calls=56*n, replayed_ticks=n*560, score=None)


def progress(pilot, full, location=HERE):
    plan = build(pilot, full)
    require(pin(plan) == pin(load((HERE/'plan.json').read_bytes())), 'registration changed')
    records = kit_records(full, FULL)
    names = {f'part-{j:02d}.json.gz':j for j in PARTS}
    parts = {}
    for path in sorted(location.glob('part-*')):
        require(path.name in names and path.is_file() and not path.is_symlink(), 'unexpected group')
        k = names[path.name]
        parts[k] = recount(records, plan, k, load(gzip.decompress(path.read_bytes())))
    n = 12 + sum(row['requests'] for row in parts.values())
    return dict(plan=pin(plan), protected=12, verified=n, missing_receipts=410-n, groups=parts,
                complete=n == 410, score=None, can_issue=False)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pilot',type=Path)
    ap.add_argument('full',type=Path)
    ap.add_argument('--freeze',action='store_true')
    a = ap.parse_args()
    if a.freeze:
        data = build(a.pilot, a.full)
        with (HERE/'plan.json').open('xb') as f:
            f.write(json.dumps(data,sort_keys=True,separators=(',',':')).encode()+b'\n')
    print(json.dumps(progress(a.pilot, a.full), sort_keys=True))
